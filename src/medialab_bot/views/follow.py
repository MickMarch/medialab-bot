"""The options of Follow: whether to download too, what to wait for, where to
start, and in which resolution. Nothing is saved before its button is pressed."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace

import discord
from medialab_contracts import (
    DEFAULT_FOLLOW_RESOLUTION,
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

from medialab_bot.constants import DISCORD_SELECT_MAX_OPTIONS
from medialab_bot.titles import Title, level_of
from medialab_bot.views.base import ActButton, PrivateView, Reply

START_LABEL = "Follow"
SAVE_LABEL = "Save"
LEVEL_LABELS = {
    FollowLevel.DOWNLOAD: ("Download automatically", "As soon as it is out"),
    FollowLevel.UPDATES: ("Updates only", "A message about release dates, no download"),
}
QUALITY_LABELS = {
    MovieQuality.HOME: ("Home release", "Waits for the digital or disc version"),
    MovieQuality.CAM_FIRST: (
        "Cam until then",
        "Takes a cinema recording first and replaces it later",
    ),
}
NEW_ONLY_LABEL = "New episodes only, from today"
# The gateway keeps the day it started when this was chosen before.
STILL_NEW_ONLY_LABEL = "New episodes only"
BEGINNING_LABEL = "From the beginning"
_NEW_ONLY, _BEGINNING = "new", "beginning"
_FIXED_STARTS = 2

type Request = FollowRequest | MovieFollowRequest
type Save = Callable[[Reply, Request], Awaitable[None]]


@dataclass(frozen=True)
class FollowOptions:
    """What the form holds while it is filled in."""

    title: Title
    seasons: Sequence[Season] = ()
    current: WatchlistItem | None = None
    """Set when the title is followed already."""
    level: FollowLevel = FollowLevel.DOWNLOAD
    quality: MovieQuality = MovieQuality.HOME
    start: FollowStart = field(default_factory=lambda: FollowStart(mode=FollowStartMode.NEW_ONLY))
    resolution: str = DEFAULT_FOLLOW_RESOLUTION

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
                options, start=current.follow.start, resolution=current.follow.resolution
            )
        if title.start is not None or title.resolution is not None:
            # "Follow the bear from season 3" is about downloading.
            options = replace(options, level=FollowLevel.DOWNLOAD)
        return replace(
            options,
            start=title.start or options.start,
            resolution=title.resolution or options.resolution,
        )

    def request(self) -> Request:
        if not self.title.is_show:
            return MovieFollowRequest(
                level=self.level, quality=self.quality, resolution=self.resolution
            )
        kept = self.current.follow if self.current is not None else None
        if kept is None:
            return FollowRequest(level=self.level, start=self.start, resolution=self.resolution)
        # What only the web UI can choose stays as it was chosen there.
        return FollowRequest(
            level=self.level,
            start=self.start,
            resolution=self.resolution,
            numbering=kept.numbering,
            episode_group_id=kept.episode_group_id,
            prefer_multi_audio=kept.prefer_multi_audio,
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
                START_LABEL if options.current is None else SAVE_LABEL,
                lambda reply: save(reply, options.request()),
                once=True,
                style=discord.ButtonStyle.success,
            )
        )

    def _add_download_fields(self) -> None:
        if self.options.title.is_show:
            self.add_item(self._start_field())
            if self.options.start.mode is FollowStartMode.FROM:
                self.add_item(self._episode_field(self.options.start))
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
            [discord.SelectOption(label=name, value=name) for name in PICK_RESOLUTIONS],
            self.options.resolution,
            lambda value: self._with(resolution=value),
        )

    def _start_field(self) -> _Field:
        start = self.options.start
        numbers = [season.season for season in self.options.seasons]
        if start.season is not None and start.season not in numbers:
            numbers.append(start.season)
        # The latest seasons are the likely ones when not all fit.
        numbers = sorted(numbers)[-(DISCORD_SELECT_MAX_OPTIONS - _FIXED_STARTS) :]
        if start.season is not None and start.season not in numbers:
            numbers[0] = start.season
        chosen = {FollowStartMode.NEW_ONLY: _NEW_ONLY, FollowStartMode.BEGINNING: _BEGINNING}.get(
            start.mode, str(start.season)
        )
        return _Field(
            [
                discord.SelectOption(label=self._new_only_label(), value=_NEW_ONLY),
                discord.SelectOption(label=BEGINNING_LABEL, value=_BEGINNING),
                *(
                    discord.SelectOption(label=f"From season {number}", value=str(number))
                    for number in numbers
                ),
            ],
            chosen,
            lambda value: self._with(start=self._start(value)),
        )

    def _new_only_label(self) -> str:
        follow = self.options.current.follow if self.options.current is not None else None
        since_then = follow is not None and follow.start.mode is FollowStartMode.NEW_ONLY
        return STILL_NEW_ONLY_LABEL if since_then else NEW_ONLY_LABEL

    @staticmethod
    def _start(value: str) -> FollowStart:
        if value == _NEW_ONLY:
            return FollowStart(mode=FollowStartMode.NEW_ONLY)
        if value == _BEGINNING:
            return FollowStart(mode=FollowStartMode.BEGINNING)
        return FollowStart(mode=FollowStartMode.FROM, season=int(value), episode=1)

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
