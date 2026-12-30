"""The options of a title: whether to add it or only send news, what to wait for,
which seasons, and in which resolution. Nothing is saved before its button is pressed."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace

import discord
from medialab_contracts import (
    PICK_RESOLUTIONS,
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MovieFollowRequest,
    MovieQuality,
    Season,
    WatchlistItem,
)

from medialab_bot.constants import ADD_LABEL, DISCORD_SELECT_MAX_OPTIONS, KEEP_POSTED_LABEL
from medialab_bot.titles import Title, level_of
from medialab_bot.views.base import ActButton, PrivateView, Reply

SAVE_LABEL = "Save"
LEVEL_LABELS = {
    FollowLevel.DOWNLOAD: (ADD_LABEL, "As soon as there is a good copy"),
    FollowLevel.UPDATES: (KEEP_POSTED_LABEL, "News about its dates, nothing is added"),
}
QUALITY_LABELS = {
    MovieQuality.HOME: ("Home release", "Waits for the digital or disc version"),
    MovieQuality.CAM_FIRST: (
        "Cam until then",
        "Takes a cinema recording first and replaces it later",
    ),
}
NEW_ONLY_LABEL = "Only new episodes"
WHOLE_SHOW_LABEL = "The whole show"
SOME_SEASONS_LABEL = "Some seasons"
KEEP_ADDING_LABEL = "Keep adding new episodes"
FROM_SETTINGS_LABEL = "Resolution from the settings"
_NEW_ONLY, _BEGINNING, _SEASONS = "new", "beginning", "seasons"
_FIXED_STARTS = 3
_FROM_SETTINGS = "settings"

type Request = FollowRequest | MovieFollowRequest
type Save = Callable[[Reply, Request], Awaitable[None]]


@dataclass(frozen=True)
class FollowOptions:
    """What the form holds while it is filled in."""

    title: Title
    seasons: Sequence[Season] = ()
    current: WatchlistItem | None = None
    """Set when the title is on Coming Up already."""
    level: FollowLevel = FollowLevel.DOWNLOAD
    quality: MovieQuality = MovieQuality.HOME
    start: FollowStart = field(default_factory=lambda: FollowStart(mode=FollowStartMode.NEW_ONLY))
    keep_adding: bool = True
    """Whether episodes that air from now on are added too."""
    resolution: str | None = None
    """None leaves it to the settings."""

    @classmethod
    def for_title(
        cls, title: Title, seasons: Sequence[Season], current: WatchlistItem | None
    ) -> "FollowOptions":
        options = cls(title=title, seasons=seasons, current=current)
        if current is not None:
            options = replace(options, level=level_of(current))
        if current is not None and current.movie is not None:
            options = replace(
                options, quality=current.movie.quality, resolution=current.movie.resolution
            )
        elif current is not None and current.follow is not None:
            options = replace(
                options,
                start=current.follow.start,
                keep_adding=current.follow.new_episodes,
                resolution=current.follow.resolution,
            )
        if title.start is not None or title.resolution is not None:
            # "Add the bear from season 3" is about more than news.
            options = replace(options, level=FollowLevel.DOWNLOAD)
        return replace(
            options,
            start=title.start or options.start,
            resolution=title.resolution or options.resolution,
        )

    @property
    def is_new_only(self) -> bool:
        return self.start.mode is FollowStartMode.NEW_ONLY

    def request(self) -> Request:
        chosen = {} if self.resolution is None else {"resolution": self.resolution}
        if not self.title.is_show:
            return MovieFollowRequest(level=self.level, quality=self.quality, **chosen)
        kept = self.current.follow if self.current is not None else None
        if kept is not None:
            # What only the web UI can choose stays as it was chosen there.
            chosen |= {
                "numbering": kept.numbering,
                "episode_group_id": kept.episode_group_id,
                "prefer_multi_audio": kept.prefer_multi_audio,
            }
        return FollowRequest(
            level=self.level,
            start=self.start,
            new_episodes=self.keep_adding or self.is_new_only,
            **chosen,
        )


class _Field(discord.ui.Select):
    """One question. An answer re-renders the form."""

    def __init__(
        self,
        options: Sequence[discord.SelectOption],
        chosen: str,
        with_answer: Callable[[str], "FollowForm"],
    ) -> None:
        for option in options:
            option.default = option.value == chosen
        super().__init__(options=list(options[:DISCORD_SELECT_MAX_OPTIONS]))
        self._with_answer = with_answer

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.view is not None:
            self.view.stop()
        await interaction.response.edit_message(view=self._with_answer(self.values[0]))


class _SeasonsField(discord.ui.Select):
    """Several seasons at once."""

    def __init__(
        self,
        numbers: Sequence[int],
        chosen: Sequence[int],
        with_answer: Callable[[list[int]], "FollowForm"],
    ) -> None:
        super().__init__(
            max_values=len(numbers),
            options=[
                discord.SelectOption(label=f"Season {n}", value=str(n), default=n in chosen)
                for n in numbers
            ],
        )
        # Chosen in the web UI, where a longer list fits.
        self._not_shown = [season for season in chosen if season not in numbers]
        self._with_answer = with_answer

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.view is not None:
            self.view.stop()
        seasons = [*self._not_shown, *map(int, self.values)]
        await interaction.response.edit_message(view=self._with_answer(seasons))


class _KeepAdding(discord.ui.Button):
    """A switch: a press turns it and re-renders the form."""

    def __init__(self, is_on: bool, turned: Callable[[], "FollowForm"]) -> None:
        super().__init__(label=f"{KEEP_ADDING_LABEL}: {'on' if is_on else 'off'}")
        self._turned = turned

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.view is not None:
            self.view.stop()
        await interaction.response.edit_message(view=self._turned())


class FollowForm(PrivateView):
    def __init__(self, options: FollowOptions, save: Save) -> None:
        super().__init__()
        self.options = options
        self._save = save
        self.add_item(self._level_field())
        if options.level is FollowLevel.DOWNLOAD:
            self._add_download_fields()
        self.add_item(
            ActButton(
                LEVEL_LABELS[options.level][0] if options.current is None else SAVE_LABEL,
                lambda reply: save(reply, options.request()),
                once=True,
                style=discord.ButtonStyle.success,
            )
        )
        is_adding_a_show = options.title.is_show and options.level is FollowLevel.DOWNLOAD
        if is_adding_a_show and not options.is_new_only:
            is_on = options.keep_adding
            self.add_item(_KeepAdding(is_on, lambda: self._with(keep_adding=not is_on)))

    def _add_download_fields(self) -> None:
        if self.options.title.is_show:
            self.add_item(self._start_field())
            if self.options.start.mode is FollowStartMode.FROM:
                self.add_item(self._episode_field(self.options.start))
            elif self.options.start.mode is FollowStartMode.SEASONS:
                self.add_item(self._seasons_field(self.options.start))
        else:
            self.add_item(self._quality_field())
        self.add_item(self._resolution_field())

    def _with(self, **answers: object) -> "FollowForm":
        return FollowForm(replace(self.options, **answers), self._save)

    def _level_field(self) -> _Field:
        return _Field(
            [
                discord.SelectOption(label=label, value=level.value, description=hint)
                for level, (label, hint) in LEVEL_LABELS.items()
            ],
            self.options.level.value,
            lambda value: self._with(level=FollowLevel(value)),
        )

    def _quality_field(self) -> _Field:
        return _Field(
            [
                discord.SelectOption(label=label, value=quality.value, description=hint)
                for quality, (label, hint) in QUALITY_LABELS.items()
            ],
            self.options.quality.value,
            lambda value: self._with(quality=MovieQuality(value)),
        )

    def _resolution_field(self) -> _Field:
        return _Field(
            [
                discord.SelectOption(label=FROM_SETTINGS_LABEL, value=_FROM_SETTINGS),
                *(discord.SelectOption(label=name, value=name) for name in PICK_RESOLUTIONS),
            ],
            self.options.resolution or _FROM_SETTINGS,
            lambda value: self._with(resolution=None if value == _FROM_SETTINGS else value),
        )

    @property
    def _season_numbers(self) -> list[int]:
        return sorted(season.season for season in self.options.seasons)

    def _start_field(self) -> _Field:
        start = self.options.start
        numbers = self._season_numbers
        if start.season is not None and start.season not in numbers:
            numbers = sorted([*numbers, start.season])
        # The latest seasons are the likely ones when not all fit.
        numbers = numbers[-(DISCORD_SELECT_MAX_OPTIONS - _FIXED_STARTS) :]
        if start.season is not None and start.season not in numbers:
            numbers[0] = start.season
        chosen = {
            FollowStartMode.NEW_ONLY: _NEW_ONLY,
            FollowStartMode.BEGINNING: _BEGINNING,
            FollowStartMode.SEASONS: _SEASONS,
        }.get(start.mode, str(start.season))
        options = [
            discord.SelectOption(label=WHOLE_SHOW_LABEL, value=_BEGINNING),
            discord.SelectOption(label=NEW_ONLY_LABEL, value=_NEW_ONLY),
        ]
        if self._season_numbers or start.seasons:
            options.insert(1, discord.SelectOption(label=SOME_SEASONS_LABEL, value=_SEASONS))
        options += [
            discord.SelectOption(label=f"From season {number}", value=str(number))
            for number in numbers
        ]
        return _Field(options, chosen, lambda value: self._with(start=self._start(value)))

    def _start(self, value: str) -> FollowStart:
        if value == _NEW_ONLY:
            return FollowStart(mode=FollowStartMode.NEW_ONLY)
        if value == _BEGINNING:
            return FollowStart(mode=FollowStartMode.BEGINNING)
        if value == _SEASONS:
            # One has to be chosen; the latest is the likely one.
            seasons = self.options.start.seasons or self._season_numbers[-1:]
            return FollowStart(mode=FollowStartMode.SEASONS, seasons=seasons)
        return FollowStart(mode=FollowStartMode.FROM, season=int(value), episode=1)

    def _seasons_field(self, start: FollowStart) -> _SeasonsField:
        numbers = self._season_numbers or start.seasons
        return _SeasonsField(
            numbers[-DISCORD_SELECT_MAX_OPTIONS:],
            start.seasons,
            lambda seasons: self._with(
                start=FollowStart(mode=FollowStartMode.SEASONS, seasons=seasons)
            ),
        )

    def _episode_field(self, start: FollowStart) -> _Field:
        chosen = start.episode or 1
        count = next(
            (s.episode_count for s in self.options.seasons if s.season == start.season), chosen
        )
        numbers = list(range(1, max(count, 1) + 1))[:DISCORD_SELECT_MAX_OPTIONS]
        if chosen not in numbers:
            numbers[-1] = chosen
        return _Field(
            [
                discord.SelectOption(label=f"From episode {number}", value=str(number))
                for number in numbers
            ],
            str(chosen),
            lambda value: self._with(
                start=FollowStart(
                    mode=FollowStartMode.FROM, season=start.season, episode=int(value)
                )
            ),
        )
