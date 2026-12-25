"""The seasons and episodes of a show: what there is, and what is missing."""

from collections import defaultdict
from collections.abc import Sequence
from functools import partial

import discord
from medialab_contracts import EpisodeState, Season, ShowBrowseResponse, WatchlistKind

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part, TitleAct
from medialab_bot.constants import CHOOSE_LABEL, IN_LIBRARY_MARKER, ONE_TAP_LABEL
from medialab_bot.embeds import title_list_embed
from medialab_bot.format import as_text
from medialab_bot.titles import Title
from medialab_bot.views.base import ActButton, ActView, Option, Reply

NOT_A_SHOW_TEXT = "**{name}** is a movie, so it has no episodes."
NO_SEASONS_TEXT = "TMDB lists no seasons for **{name}** yet."
NOTHING_MISSING_TEXT = "Nothing is missing from **{name}**: every episode that is out is there."
_CHOOSE_SEASON = "Choose a season..."
_CHOOSE_EPISODE = "Choose an episode..."
RETRY_AUTOMATICALLY_LABEL = "Look for it again"
# Season 0 is Specials, which no release names as a season.
_FIRST_SEASON = 1


def episode_state(episode: EpisodeState) -> str:
    if episode.in_library:
        return IN_LIBRARY_MARKER
    if episode.queued_job_id:
        return "downloading"
    if not episode.aired:
        return f"out {episode.air_date.isoformat()}" if episode.air_date else "not out yet"
    if episode.wanted:
        return "will be downloaded automatically"
    return "missing"


def is_missing(episode: EpisodeState) -> bool:
    return (
        episode.aired
        and not episode.in_library
        and not episode.queued_job_id
        and episode.season >= _FIRST_SEASON
    )


def as_ranges(numbers: Sequence[int]) -> str:
    """``1-3, 5``."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}-{r[-1]}" for r in runs)


class EpisodeActions(Part):
    async def load(self, title: Title) -> ShowBrowseResponse | None:
        """With what following it did, when it is followed."""
        if title.tmdb_id is None:
            return None
        show = await self._client.browse_show(title.tmdb_id)
        if show is not None and show.watchlist_kind is WatchlistKind.FOLLOWING:
            return await self._client.watchlist_episodes(title.tmdb_id) or show
        return show

    @staticmethod
    def seasons(show: ShowBrowseResponse) -> list[Season]:
        return sorted(
            (season for season in show.seasons if season.season >= _FIRST_SEASON),
            key=lambda season: season.season,
        )

    async def _show(self, reply: Reply, title: Title) -> ShowBrowseResponse | None:
        """The show, or None once the person was told why not."""
        reply.talk.title = title
        if not title.is_show:
            await reply.say(NOT_A_SHOW_TEXT.format(name=as_text(title.name)))
            return None
        show = await self.load(title)
        if show is None:
            await reply.say(NO_ANSWER_MESSAGE)
        elif not self.seasons(show):
            await reply.say(NO_SEASONS_TEXT.format(name=as_text(title.name)))
            return None
        return show

    async def pick_season(
        self, reply: Reply, title: Title, act: TitleAct, *, last: Sequence[Option] = ()
    ) -> None:
        show = await self._show(reply, title)
        if show is None:
            return
        await reply.offer(
            f"Which part of **{as_text(title.name)}**?",
            [*self._season_options(show, title, act), *last],
            placeholder=_CHOOSE_SEASON,
        )

    def _season_options(
        self, show: ShowBrowseResponse, title: Title, act: TitleAct
    ) -> list[Option]:
        have = self._in_library(show)
        options = []
        for season in self.seasons(show):
            # An episode without its season waits for this answer.
            part = title.part(season.season, title.episode if title.season is None else None)
            options.append(
                Option(
                    label=f"Season {season.season}",
                    details=f"{season.episode_count} episodes, {have[season.season]} in Jellyfin",
                    act=partial(self._act_on, title=part, act=act),
                    title=part,
                    number=season.season,
                )
            )
        return options

    @staticmethod
    async def _act_on(reply: Reply, *, title: Title, act: TitleAct) -> None:
        await act(reply, title)

    @staticmethod
    def _in_library(show: ShowBrowseResponse) -> dict[int, int]:
        have: dict[int, int] = defaultdict(int)
        for episode in show.episodes:
            have[episode.season] += episode.in_library
        return have

    async def pick_episode(self, reply: Reply, title: Title, act: TitleAct) -> None:
        show = await self._show(reply, title)
        if show is not None:
            await self._offer_episodes(reply, show, title, act)

    async def _offer_episodes(
        self, reply: Reply, show: ShowBrowseResponse, title: Title, act: TitleAct
    ) -> None:
        episodes = [e for e in show.episodes if e.season == title.season]
        if not episodes:
            await reply.say(f"There is no {as_text(title.name)}.")
            return
        lines = [
            f"{'**' if is_missing(e) else ''}{e.episode}. {as_text(e.title)}"
            f"{'**' if is_missing(e) else ''} - {episode_state(e)}"
            for e in episodes
        ]
        options = []
        for episode in episodes:
            part = title.part(episode.season, episode.episode)
            options.append(
                Option(
                    label=f"{episode.episode}. {episode.title}",
                    details=episode_state(episode),
                    act=partial(self._act_on, title=part, act=act),
                    title=part,
                    number=episode.episode,
                )
            )
        await reply.offer(
            "",
            options,
            embed=title_list_embed(title.name, lines),
            buttons=[
                ActButton(
                    "Download season",
                    partial(self._download, title=title),
                    style=discord.ButtonStyle.primary,
                )
            ],
            placeholder=_CHOOSE_EPISODE,
        )

    async def _download(self, reply: Reply, *, title: Title) -> None:
        await self._actions.downloads.confirm(reply, title)

    async def overview(self, reply: Reply, title: Title) -> None:
        """Every season; for a season its episodes; for an episode that one."""
        show = await self._show(reply, title)
        if show is None:
            return
        if title.season is not None and title.episode is not None:
            await self._episode(reply, show, title)
            return
        if title.season is not None:
            await self._offer_episodes(reply, show, title, self.overview)
            return
        have = self._in_library(show)
        lines = [
            f"Season {s.season}: {have[s.season]} of {s.episode_count} in Jellyfin"
            for s in self.seasons(show)
        ]
        coming = show.next_episode
        if coming is not None:
            when = coming.air_date.isoformat() if coming.air_date else "soon"
            lines.append(f"\nNext: season {coming.season}, episode {coming.episode}, {when}")
        await reply.offer(
            "",
            self._season_options(show, title, self.overview),
            embed=title_list_embed(title.name, lines),
            buttons=[ActButton("What is missing", partial(self._missing, title=title))],
            placeholder=_CHOOSE_SEASON,
        )

    async def _episode(self, reply: Reply, show: ShowBrowseResponse, title: Title) -> None:
        episode = next(
            (e for e in show.episodes if (e.season, e.episode) == (title.season, title.episode)),
            None,
        )
        if episode is None:
            await reply.say(f"There is no {as_text(title.name)}.")
            return
        buttons = [
            ActButton(
                ONE_TAP_LABEL,
                partial(self._download, title=title),
                style=discord.ButtonStyle.primary,
            ),
            ActButton(CHOOSE_LABEL, partial(self._choose, title=title)),
        ]
        if show.watchlist_kind is WatchlistKind.FOLLOWING and episode.submitted is not None:
            buttons.append(
                ActButton(RETRY_AUTOMATICALLY_LABEL, partial(self._retry, title=title), once=True)
            )
        embed = discord.Embed(
            title=title.name,
            description=as_text(episode.overview) or None,
            color=discord.Color.teal(),
        )
        embed.set_footer(text=episode_state(episode))
        await reply.say(f"**{as_text(episode.title)}**", embed=embed, view=ActView(*buttons))

    async def _choose(self, reply: Reply, *, title: Title) -> None:
        await self._actions.downloads.choose(reply, title)

    async def _retry(self, reply: Reply, *, title: Title) -> None:
        done = (
            title.tmdb_id is not None
            and title.season is not None
            and title.episode is not None
            and await self._client.retry_episode(title.tmdb_id, title.season, title.episode)
        )
        await reply.say(
            f"**{as_text(title.name)}** will be looked for again."
            if done
            else "That did not work, nothing was changed. Please try again."
        )

    async def missing(self, reply: Reply, title: Title) -> None:
        await self._missing(reply, title=title)

    async def _missing(self, reply: Reply, *, title: Title) -> None:
        show = await self._show(reply, title)
        if show is None:
            return
        by_season: dict[int, list[int]] = defaultdict(list)
        for episode in show.episodes:
            if is_missing(episode) and title.season in (None, episode.season):
                by_season[episode.season].append(episode.episode)
        if not by_season:
            await reply.say(NOTHING_MISSING_TEXT.format(name=as_text(title.name)))
            return
        lines = [
            f"Season {season}: {as_ranges(numbers)}"
            for season, numbers in sorted(by_season.items())
        ]
        options = [
            option
            for option in self._season_options(show, title, self.overview)
            if option.title is not None and option.title.season in by_season
        ]
        await reply.offer(
            "",
            options,
            embed=title_list_embed(f"Missing from {title.name}", lines),
            placeholder=_CHOOSE_SEASON,
        )
