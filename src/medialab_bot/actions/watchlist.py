"""Auto-download: what is on it, adding to it, and looking after what is there."""

from collections.abc import Awaitable, Callable
from functools import partial

import discord
from medialab_contracts import (
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieFollowRequest,
    MovieFollowState,
    MovieStage,
    SeasonFollowMode,
    WatchlistItem,
    WatchlistKind,
)

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.constants import IN_LIBRARY_MARKER, PAUSED_MARKER
from medialab_bot.embeds import title_embed, title_list_embed
from medialab_bot.format import as_text
from medialab_bot.matching import is_named
from medialab_bot.phrases import Wanted
from medialab_bot.titles import Title, from_watchlist
from medialab_bot.views.base import ActButton, ActView, Option, Reply
from medialab_bot.views.follow import QUALITY_LABELS, FollowForm, FollowOptions

EMPTY_MESSAGE = (
    "Nothing downloads by itself yet. Write `add dune to auto download`, or press "
    "Auto-download on any title."
)
NOT_LISTED_TEXT = "**{name}** is not on Auto-download."
NOT_CHANGED_MESSAGE = "That did not work, nothing was changed. Please try again."
_NOTHING_NEW_TEXT = "Checked **{name}**: nothing new to download."
_IN_LIBRARY_NOTE = (
    "\nIt is in your library already, and is downloaded again only if that copy is a "
    "cinema recording."
)
_HEADINGS = {
    None: "Auto-download",
    MediaType.MOVIE: "Auto-download: movies",
    MediaType.SHOW: "Auto-download: shows",
}
_STAGES = {
    MovieStage.WAITING: "waiting for the home release",
    MovieStage.SEARCHING: "searching",
    MovieStage.DOWNLOADING: "downloading",
    MovieStage.HAS_CAM: "has a cam, waiting for the home release",
    MovieStage.REPLACING: "replacing the cam",
    MovieStage.STOPPED: "stopped",
}
_PACK_CHOICES = {
    SeasonFollowMode.PACK_RETRY_TIMEOUT: "search longer",
    SeasonFollowMode.PACK_RETRY_SEEDERS: "accept fewer seeders",
    SeasonFollowMode.EPISODES: "episode by episode",
}

type _KnownItemAct = Callable[..., Awaitable[None]]
type _ItemAct = Callable[[Reply, WatchlistItem], Awaitable[None]]
type _Change = Callable[[MediaType, int], Awaitable[WatchlistItem | None]]


def _name(item: WatchlistItem) -> str:
    return as_text(from_watchlist(item).name)


def is_paused(item: WatchlistItem) -> bool:
    state = item.follow or item.movie
    return item.kind is not WatchlistKind.FOLLOWING or (state is not None and state.paused)


def start_text(start: FollowStart) -> str:
    if start.mode is FollowStartMode.FROM:
        return f"from season {start.season}, episode {start.episode}"
    return "new episodes only" if start.mode is FollowStartMode.NEW_ONLY else "from the beginning"


def _movie_text(movie: MovieFollowState) -> str:
    stage = _STAGES[movie.stage]
    home = movie.availability.home_date
    if home is not None and movie.stage in (MovieStage.WAITING, MovieStage.HAS_CAM):
        stage = f"{stage}, {home.isoformat()}"
    return stage


def item_details(item: WatchlistItem) -> str:
    """What is worth knowing at a glance; downloading by itself goes without saying."""
    parts = [item.media_type.value]
    if is_paused(item):
        parts.append(PAUSED_MARKER)
    elif item.movie is not None:
        parts.append(_movie_text(item.movie))
    if item.follow is not None and item.follow.last_submitted:
        parts.append(f"last {item.follow.last_submitted}")
    if item.in_library:
        parts.append(IN_LIBRARY_MARKER)
    return " - ".join(parts)


class WatchlistActions(Part):
    async def show_all(self, reply: Reply, media_type: MediaType | None = None) -> None:
        response = await self._client.list_watchlist(media_type=media_type)
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        if not response.items:
            await reply.say(EMPTY_MESSAGE)
            return
        lines = [f"**{_name(item)}** - {item_details(item)}" for item in response.items]
        await reply.offer(
            "",
            [
                Option(
                    label=from_watchlist(item).name,
                    details=item_details(item),
                    act=partial(self._show, item=item),
                    title=from_watchlist(item),
                )
                for item in response.items
            ],
            embed=title_list_embed(_HEADINGS[media_type], lines),
            placeholder="Choose a title...",
        )

    async def _listed(
        self, reply: Reply, wanted: Wanted, act: _ItemAct, media_type: MediaType | None = None
    ) -> None:
        response = await self._client.list_watchlist(media_type=media_type)
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        await self._actions.titles.find_among(
            reply,
            wanted,
            response.items,
            from_watchlist,
            act,
            nothing=NOT_LISTED_TEXT,
            details=item_details,
        )

    async def options(self, reply: Reply, title: Title) -> None:
        """Its state when it is on the list, else what to ask before adding it."""
        reply.talk.title = title
        response = await self._client.list_watchlist(media_type=title.media_type)
        if response is None or title.tmdb_id is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        item = next((i for i in response.items if from_watchlist(i).is_same_as(title)), None)
        if item is None or item.kind is not WatchlistKind.FOLLOWING:
            await self._form(reply, title=title, current=None)
        elif title.start is not None or title.resolution is not None:
            # "Follow the bear from season 3" of a show that is followed already.
            await self._form(reply, title=title, current=item)
        else:
            await self._show(reply, item=item)

    async def _show(self, reply: Reply, *, item: WatchlistItem) -> None:
        title = from_watchlist(item)
        reply.talk.title = title
        lines: list[str] = []
        buttons: list[discord.ui.Item] = []
        if item.movie is not None:
            label, _ = QUALITY_LABELS[item.movie.quality]
            lines += [
                f"Status: {_movie_text(item.movie)}",
                f"Quality: {label.lower()}, {item.movie.resolution}",
            ]
            if item.movie.stage is MovieStage.STOPPED:
                buttons.append(
                    ActButton(
                        "Retry",
                        partial(self._retry_movie, item=item),
                        once=True,
                        style=discord.ButtonStyle.primary,
                    )
                )
        if item.follow is not None:
            lines += [
                f"Start: {start_text(item.follow.start)}",
                f"Resolution: {item.follow.resolution}",
                f"Last started: {item.follow.last_submitted or 'nothing yet'}",
            ]
        if is_paused(item):
            lines.insert(0, "Paused.")
            buttons.append(ActButton("Resume", partial(self.resume_item, item=item), once=True))
        else:
            buttons.append(ActButton("Pause", partial(self.pause_item, item=item), once=True))
            buttons.append(ActButton("Check now", partial(self.check_item, item=item)))
        buttons += [
            ActButton("Options", partial(self._form, title=title, current=item)),
            ActButton(
                "Stop Auto-download",
                partial(self._stop, item=item),
                once=True,
                style=discord.ButtonStyle.danger,
            ),
            ActButton("Title", partial(self._title_card, title=title)),
        ]
        embed = title_embed(
            title.name, None, overview="\n".join(lines), poster_path=item.poster_path
        )
        embed.set_footer(text="On Auto-download")
        waiting = await self._pack_questions(item)
        if waiting:
            await reply.offer(
                "A season has no pack. How should it go on?",
                waiting,
                embed=embed,
                buttons=buttons,
                placeholder="Choose for the season...",
            )
        else:
            await reply.say(embed=embed, view=ActView(*buttons))

    async def _title_card(self, reply: Reply, *, title: Title) -> None:
        await self._actions.titles.card(reply, title)

    async def _pack_questions(self, item: WatchlistItem) -> list[Option]:
        if item.follow is None:
            return []
        show = await self._client.watchlist_episodes(item.tmdb_id)
        if show is None:
            return []
        return [
            Option(
                label=f"Season {state.season}: {label}",
                act=partial(self._decide, item=item, season=state.season, mode=mode),
                by_text=partial(self._confirm_decision, item=item, season=state.season, mode=mode),
            )
            for state in show.seasons_follow
            if state.mode is SeasonFollowMode.PACK_NOT_FOUND
            for mode, label in _PACK_CHOICES.items()
        ]

    async def _confirm_decision(
        self, reply: Reply, *, item: WatchlistItem, season: int, mode: SeasonFollowMode
    ) -> None:
        await reply.say(
            f"**{_name(item)}**, season {season}: {_PACK_CHOICES[mode]}?",
            view=ActView(
                ActButton(
                    "Yes",
                    partial(self._decide, item=item, season=season, mode=mode),
                    once=True,
                    style=discord.ButtonStyle.primary,
                )
            ),
        )

    async def _decide(
        self, reply: Reply, *, item: WatchlistItem, season: int, mode: SeasonFollowMode
    ) -> None:
        done = await self._client.decide_season(item.tmdb_id, season, mode)
        await reply.say(
            NOT_CHANGED_MESSAGE
            if done is None
            else f"**{_name(item)}**, season {season}: {_PACK_CHOICES[mode]}."
        )

    async def _form(self, reply: Reply, *, title: Title, current: WatchlistItem | None) -> None:
        seasons = []
        if title.is_show:
            show = await self._actions.episodes.load(title)
            if show is None:
                await reply.say(NO_ANSWER_MESSAGE)
                return
            seasons = self._actions.episodes.seasons(show)
        note = _IN_LIBRARY_NOTE if title.in_library and not title.is_show else ""
        await reply.say(
            f"Auto-download **{as_text(title.name_without_scope)}**:{note}",
            view=FollowForm(
                FollowOptions.for_title(title, seasons, current), partial(self._save, title)
            ),
        )

    async def _save(
        self, title: Title, reply: Reply, request: FollowRequest | MovieFollowRequest
    ) -> None:
        """Only the button of the form leads here."""
        if title.tmdb_id is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        listed = await self._client.list_watchlist(media_type=title.media_type)
        if listed is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        added = next((i for i in listed.items if from_watchlist(i).is_same_as(title)), None)
        if added is None:
            # The gateway starts only a title that is on the list.
            added = await self._client.add_to_watchlist(
                title.media_type, title.tmdb_id, title.watchlist_request()
            )
        started = None
        if added is not None:
            started = await self._client.follow(title.media_type, title.tmdb_id, request)
            # The message may be old: a title that was started since stays.
            if started is None and added.kind is WatchlistKind.SAVED:
                await self._client.remove_from_watchlist(title.media_type, title.tmdb_id)
        if started is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        how = (
            start_text(request.start)
            if isinstance(request, FollowRequest)
            else QUALITY_LABELS[request.quality][0].lower()
        )
        state = "stays paused" if is_paused(started) else "is on"
        await reply.say(
            f"Auto-download {state} for **{_name(started)}**: {how}, {request.resolution}."
        )

    async def stop(self, reply: Reply, wanted: Wanted) -> None:
        await self._listed(reply, wanted, self._confirm_stop)

    async def _confirm_stop(self, reply: Reply, item: WatchlistItem) -> None:
        reply.talk.title = from_watchlist(item)
        await reply.say(
            f"Stop Auto-download of **{_name(item)}**? Its files stay.",
            view=ActView(
                ActButton(
                    "Stop Auto-download",
                    partial(self._stop, item=item),
                    once=True,
                    style=discord.ButtonStyle.danger,
                )
            ),
        )

    async def _stop(self, reply: Reply, *, item: WatchlistItem) -> None:
        done = await self._client.remove_from_watchlist(item.media_type, item.tmdb_id)
        await reply.say(
            f"**{_name(item)}** no longer downloads by itself. Its files stay."
            if done
            else NOT_CHANGED_MESSAGE
        )

    async def _at_once(self, reply: Reply, wanted: Wanted, label: str, act: _KnownItemAct) -> None:
        """Done without a button, unless the name only resembles what was written."""

        pointed_at = self._actions.titles.settled(reply, wanted) is not None

        async def act_if_sure(reply: Reply, item: WatchlistItem) -> None:
            title = from_watchlist(item)
            if pointed_at or is_named(title, wanted):
                await act(reply, item=item)
                return
            reply.talk.title = title
            button = ActButton(
                label, partial(act, item=item), once=True, style=discord.ButtonStyle.primary
            )
            await reply.say(f"Do you mean **{_name(item)}**?", view=ActView(button))

        await self._listed(reply, wanted, act_if_sure)

    async def pause(self, reply: Reply, wanted: Wanted) -> None:
        await self._at_once(reply, wanted, "Pause", self.pause_item)

    async def resume(self, reply: Reply, wanted: Wanted) -> None:
        await self._at_once(reply, wanted, "Resume", self.resume_item)

    async def check(self, reply: Reply, wanted: Wanted) -> None:
        await self._at_once(reply, wanted, "Check now", self.check_item)

    async def pause_item(self, reply: Reply, *, item: WatchlistItem) -> None:
        await self._change(reply, item, self._client.pause_follow, "Paused **{name}**.")

    async def resume_item(self, reply: Reply, *, item: WatchlistItem) -> None:
        await self._change(
            reply, item, self._client.resume_follow, "**{name}** downloads by itself again."
        )

    async def _retry_movie(self, reply: Reply, *, item: WatchlistItem) -> None:
        await self._change(
            reply,
            item,
            lambda _, tmdb_id: self._client.retry_movie(tmdb_id),
            "Searching for **{name}** again.",
        )

    async def _change(self, reply: Reply, item: WatchlistItem, change: _Change, done: str) -> None:
        reply.talk.title = from_watchlist(item)
        changed = await change(item.media_type, item.tmdb_id)
        await reply.say(NOT_CHANGED_MESSAGE if changed is None else done.format(name=_name(item)))

    async def check_item(self, reply: Reply, *, item: WatchlistItem) -> None:
        reply.talk.title = from_watchlist(item)
        await reply.busy(f"Checking **{_name(item)}**, this can take a minute...")
        result = await self._client.check_follow(item.media_type, item.tmdb_id)
        if result is None:
            await reply.say("The check failed at the gateway.")
        elif result.submitted:
            names = as_text(", ".join(result.submitted))
            await reply.say(f"**{_name(item)}**: started {names}.")
        else:
            await reply.say(_NOTHING_NEW_TEXT.format(name=_name(item)))
