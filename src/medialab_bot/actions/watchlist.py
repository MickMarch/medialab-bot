"""Coming Up: what was added and its dates, adding a title, and looking after it."""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial

import discord
from medialab_contracts import (
    FollowedTitle,
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    FollowState,
    MediaType,
    MovieFollowRequest,
    MovieFollowState,
    MovieStage,
    SeasonFollowMode,
    WatchlistItem,
    WatchlistKind,
)

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.client import RefusedError
from medialab_bot.constants import (
    ADD_LABEL,
    ADDING_TEXT,
    COMING_UP,
    IN_LIBRARY_MARKER,
    KEEP_POSTED_LABEL,
    LOOKING_TEXT,
    UPDATES_MARKER,
    WAITS_FOR_ADMIN_TEXT,
)
from medialab_bot.embeds import title_embed, title_list_embed
from medialab_bot.format import as_text
from medialab_bot.matching import is_named
from medialab_bot.phrases import Wanted
from medialab_bot.releases import day_text, upcoming_lines
from medialab_bot.titles import Title, from_followed, from_watchlist, level_of
from medialab_bot.views.base import ActButton, ActView, Option, Reply
from medialab_bot.views.follow import QUALITY_LABELS, FollowForm, FollowOptions

EMPTY_MESSAGE = (
    "Nothing is coming up yet. Write `add dune`, or press Add to Library on a title that is not "
    "out yet."
)
NOT_LISTED_TEXT = "**{name}** is not on Coming Up."
NOT_CHANGED_MESSAGE = "That did not work, nothing was changed. Please try again."
_NOTHING_NEW_TEXT = "Checked **{name}**: nothing new to add."
_IN_LIBRARY_NOTE = (
    "\nIt is in your library already, and is added again only if that copy is a cinema recording."
)
_HEADINGS = {
    None: COMING_UP,
    MediaType.MOVIE: f"{COMING_UP}: movies",
    MediaType.SHOW: f"{COMING_UP}: shows",
}
_UPCOMING_HEADING = "Release dates"
_POSTED_TEXT = "Keeping you posted about **{name}**. Nothing is added."
_ADDED_TEXT = "**{name}** is on its way: {how}. It is added as soon as there is a good copy."
_ADDED_AGAIN_TEXT = "**{name}** is added as soon as there is a good copy."
_CHANGED_SINCE_TEXT = (
    "**{name}** was changed since this message, so nothing was saved. Its options now:"
)
_GONE_SINCE_TEXT = (
    "**{name}** left Coming Up since this message, so nothing was saved. To add it again, write "
    "`add` and its name."
)
_POST_QUESTION = "Keep you posted about **{name}**, without adding it?"
_STAGES = {
    MovieStage.WAITING: "coming, no date yet",
    MovieStage.SEARCHING: LOOKING_TEXT,
    MovieStage.DOWNLOADING: ADDING_TEXT,
    MovieStage.HAS_CAM: "cinema recording in the library, waiting for the home release",
    MovieStage.REPLACING: "adding the home release in place of the recording",
    MovieStage.STOPPED: "delayed: its copy failed or was deleted",
}
_PACK_CHOICES = {
    SeasonFollowMode.PACK_RETRY_TIMEOUT: "search longer",
    SeasonFollowMode.PACK_RETRY_SEEDERS: "accept rarer copies",
    SeasonFollowMode.EPISODES: "episode by episode",
}
_UPCOMING_CUT_NOTE = "There is more than fits here."

type _KnownItemAct = Callable[..., Awaitable[None]]
type _ItemAct = Callable[[Reply, WatchlistItem], Awaitable[None]]
type _Change = Callable[[MediaType, int], Awaitable[WatchlistItem | None]]


def _name(item: WatchlistItem) -> str:
    return as_text(from_watchlist(item).name)


def is_updates_only(item: WatchlistItem) -> bool:
    return level_of(item) is FollowLevel.UPDATES


def _stop_texts(item: WatchlistItem) -> tuple[str, str]:
    """What the button that takes it off the list says, and what is asked before."""
    name = _name(item)
    if is_updates_only(item):
        return "Stop keeping me posted", f"Stop keeping you posted about **{name}**?"
    if item.follow is None:
        return "Remove", f"Remove **{name}** from {COMING_UP}?"
    if item.follow.new_episodes:
        return "Stop adding new episodes", f"Stop adding new episodes of **{name}**?"
    return "Stop adding the rest", f"Stop adding the rest of **{name}**?"


def start_text(start: FollowStart) -> str:
    match start.mode:
        case FollowStartMode.FROM:
            return f"from season {start.season}, episode {start.episode}"
        case FollowStartMode.SEASONS:
            plural = "" if len(start.seasons) == 1 else "s"
            return f"season{plural} {', '.join(map(str, start.seasons))}"
        case FollowStartMode.NEW_ONLY:
            return "only new episodes"
    return "the whole show"


def _show_text(follow: FollowState) -> str:
    text = start_text(follow.start)
    if follow.start.mode is FollowStartMode.NEW_ONLY:
        return text
    return f"{text}, {'and' if follow.new_episodes else 'without'} new episodes"


def _movie_text(movie: MovieFollowState) -> str:
    stage = _STAGES[movie.stage]
    home = movie.availability.home_date
    if home is None:
        return stage
    if movie.stage is MovieStage.WAITING:
        return f"coming {day_text(home)}"
    return f"{stage}, {day_text(home)}" if movie.stage is MovieStage.HAS_CAM else stage


_NOT_CHOSEN = {"followed_at", "last_checked_at", "last_submitted"}


def _capitalized(text: str) -> str:
    """The first letter only: a month keeps its own."""
    return text[:1].upper() + text[1:]


def _chosen(item: WatchlistItem | None) -> object:
    """What was chosen for a title that is on the list; None for another one."""
    if item is None or item.kind is not WatchlistKind.FOLLOWING:
        return None
    if item.follow is not None:
        return item.follow.model_dump(exclude=_NOT_CHOSEN)
    movie = item.movie
    return (movie.quality, movie.resolution, movie.paused) if movie is not None else None


def item_details(item: WatchlistItem) -> str:
    """What is worth knowing at a glance; that it is added goes without saying."""
    parts = [item.media_type.value]
    if is_updates_only(item):
        parts.append(UPDATES_MARKER)
    elif item.movie is not None:
        parts.append(_movie_text(item.movie))
    if item.follow is not None and item.follow.last_submitted:
        parts.append(f"last added {item.follow.last_submitted}")
    if item.waits_for_admin:
        parts.append(WAITS_FOR_ADMIN_TEXT)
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

    async def upcoming(self, reply: Reply, media_type: MediaType | None = None) -> None:
        """The release dates of what is on the list; a pick shows its options."""
        response = await self._client.upcoming()
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        playing = [m for m in response.in_cinemas if media_type in (None, m.media_type)]
        releases = [r for r in response.releases if media_type in (None, r.media_type)]
        undated = [t for t in response.undated if media_type in (None, t.media_type)]
        ended = [t for t in response.ended if media_type in (None, t.media_type)]
        if not (playing or releases or undated or ended):
            await reply.say(EMPTY_MESSAGE)
            return
        # A movie can have two dates.
        followed: dict[tuple[MediaType, int], FollowedTitle] = {}
        for entry in (*playing, *releases, *ended, *undated):
            followed.setdefault((entry.media_type, entry.tmdb_id), entry)
        titles = [from_followed(entry) for entry in followed.values()]
        await reply.offer(
            "",
            [
                Option(
                    label=title.name,
                    details=title.details,
                    act=partial(self._options_of, title=title),
                    title=title,
                )
                for title in titles
            ],
            embed=title_list_embed(
                _UPCOMING_HEADING,
                upcoming_lines(playing, releases, undated, ended),
                cut_note=_UPCOMING_CUT_NOTE,
            ),
            placeholder="Choose a title...",
        )

    async def _options_of(self, reply: Reply, *, title: Title) -> None:
        await self.options(reply, title)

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

    async def add(self, reply: Reply, title: Title) -> None:
        """The form of a title that is not on the list, about the whole show unless
        something else was written."""
        await self.options(reply, title, usual=FollowStart(mode=FollowStartMode.BEGINNING))

    async def options(
        self, reply: Reply, title: Title, *, usual: FollowStart | None = None
    ) -> None:
        """Its state when it is on the list, else what to ask before adding it."""
        reply.talk.title = title
        response = await self._client.list_watchlist(media_type=title.media_type)
        if response is None or title.tmdb_id is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        item = next((i for i in response.items if from_watchlist(i).is_same_as(title)), None)
        if item is None or item.kind is not WatchlistKind.FOLLOWING:
            if title.is_show and title.start is None:
                title = replace(title, start=usual)
            await self._form(reply, title=title, current=None)
        elif title.start is not None or title.resolution is not None:
            # "Add the bear from season 3" of a show that is on the list already.
            await self._form(reply, title=title, current=item)
        elif usual is not None and item.follow is not None and is_updates_only(item):
            await self._ask_what(reply, item=item)
        else:
            await self._show(reply, item=item)

    async def _ask_what(self, reply: Reply, *, item: WatchlistItem) -> None:
        """What to add of a show with news only: what was chosen before, or the
        whole show when that was only news about new episodes."""
        title = from_watchlist(item)
        if item.follow is not None:
            is_news = item.follow.start.mode is FollowStartMode.NEW_ONLY
            start = FollowStart(mode=FollowStartMode.BEGINNING) if is_news else item.follow.start
            title = replace(title, start=start)
        await self._form(reply, title=title, current=item)

    async def _show(self, reply: Reply, *, item: WatchlistItem) -> None:
        title = from_watchlist(item)
        reply.talk.title = title
        updates_only = is_updates_only(item)
        lines = [UPDATES_MARKER.capitalize()] if updates_only else []
        buttons: list[discord.ui.Item] = []
        if item.movie is not None:
            label, _ = QUALITY_LABELS[item.movie.quality]
            if not updates_only:
                lines.append(_capitalized(_movie_text(item.movie)))
                lines.append(f"Quality: {label.lower()}, {item.movie.resolution}")
            if not updates_only and item.movie.stage is MovieStage.STOPPED:
                buttons.append(
                    ActButton(
                        "Retry",
                        partial(self._retry_movie, item=item),
                        once=True,
                        style=discord.ButtonStyle.primary,
                    )
                )
        if item.follow is not None and not updates_only:
            lines += [
                f"Adding: {_show_text(item.follow)}",
                f"Resolution: {item.follow.resolution}",
                f"Last added: {item.follow.last_submitted or 'nothing yet'}",
            ]
        if updates_only:
            if item.follow is not None:
                buttons.append(ActButton(ADD_LABEL, partial(self._ask_what, item=item)))
            else:
                buttons.append(
                    ActButton(ADD_LABEL, partial(self.resume_item, item=item), once=True)
                )
        else:
            buttons.append(
                ActButton(KEEP_POSTED_LABEL, partial(self.pause_item, item=item), once=True)
            )
            buttons.append(ActButton("Check now", partial(self.check_item, item=item)))
        buttons += [
            ActButton("Options", partial(self._form, title=title, current=item)),
            ActButton(
                _stop_texts(item)[0],
                partial(self._stop, item=item),
                once=True,
                style=discord.ButtonStyle.danger,
            ),
            ActButton("Title", partial(self._title_card, title=title)),
        ]
        embed = title_embed(
            title.name, None, overview="\n".join(lines), poster_path=item.poster_path
        )
        embed.set_footer(text=COMING_UP)
        waiting = await self._pack_questions(item)
        if waiting:
            await reply.offer(
                "A season was not found in one piece. How should it go on?",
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
            f"{ADD_LABEL}: **{as_text(title.name_without_scope)}**{note}",
            view=FollowForm(
                FollowOptions.for_title(title, seasons, current),
                partial(self._save, title, current),
            ),
        )

    async def _save(
        self,
        title: Title,
        current: WatchlistItem | None,
        reply: Reply,
        request: FollowRequest | MovieFollowRequest,
    ) -> None:
        """Only a button leads here. ``current`` is what the list held when the
        form was drawn; a form that is older than a change saves nothing."""
        if title.tmdb_id is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        listed = await self._client.list_watchlist(media_type=title.media_type)
        if listed is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        added = next((i for i in listed.items if from_watchlist(i).is_same_as(title)), None)
        if _chosen(added) != _chosen(current):
            await self._say_changed_since(reply, title, added)
            return
        if added is None:
            # The gateway starts only a title that is on the list.
            added = await self._client.add_to_watchlist(
                title.media_type, title.tmdb_id, title.watchlist_request()
            )
        started = None
        if added is not None:
            try:
                started = await self._client.follow(title.media_type, title.tmdb_id, request)
            finally:
                # The message may be old: a title that was started since stays.
                if started is None and added.kind is WatchlistKind.SAVED:
                    await self._client.remove_from_watchlist(title.media_type, title.tmdb_id)
        if started is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        name = _name(started)
        if is_updates_only(started):
            await reply.say(_POSTED_TEXT.format(name=name))
            return
        how = ""
        if started.follow is not None:
            how = f"{_show_text(started.follow)}, {started.follow.resolution}"
        elif started.movie is not None:
            quality, _ = QUALITY_LABELS[started.movie.quality]
            how = f"{quality.lower()}, {started.movie.resolution}"
        await reply.say(_ADDED_TEXT.format(name=name, how=how))

    async def _say_changed_since(
        self, reply: Reply, title: Title, item: WatchlistItem | None
    ) -> None:
        name = as_text(title.name_without_scope)
        if item is None or item.kind is not WatchlistKind.FOLLOWING:
            await reply.say(_GONE_SINCE_TEXT.format(name=name))
            return
        button = ActButton("Show it", partial(self._show, item=item))
        await reply.say(_CHANGED_SINCE_TEXT.format(name=name), view=ActView(button))

    async def add_now(self, reply: Reply, title: Title) -> None:
        """Only a button leads here: a movie to wait for, with the usual options."""
        await self._start_as_usual(reply, title, FollowLevel.DOWNLOAD)

    async def post_now(self, reply: Reply, title: Title) -> None:
        """Only a button leads here: news about a title, and nothing added."""
        await self._start_as_usual(reply, title, FollowLevel.UPDATES)

    async def _start_as_usual(self, reply: Reply, title: Title, level: FollowLevel) -> None:
        response = await self._client.list_watchlist(media_type=title.media_type)
        if response is None:
            await reply.say(NOT_CHANGED_MESSAGE)
            return
        item = next((i for i in response.items if from_watchlist(i).is_same_as(title)), None)
        if item is None or item.kind is not WatchlistKind.FOLLOWING:
            await self._save(title, item, reply, FollowOptions(title=title, level=level).request())
        elif level_of(item) is level:
            await self._show(reply, item=item)
        else:
            # Its own options stay.
            change = self.resume_item if level is FollowLevel.DOWNLOAD else self.pause_item
            await change(reply, item=item)

    async def keep_posted(self, reply: Reply, title: Title) -> None:
        """ "Keep me posted about dune": the button does it."""
        reply.talk.title = title
        button = ActButton(
            KEEP_POSTED_LABEL,
            partial(self._post_now, title=title),
            once=True,
            style=discord.ButtonStyle.primary,
        )
        name = as_text(title.name_without_scope)
        await reply.say(_POST_QUESTION.format(name=name), view=ActView(button))

    async def _post_now(self, reply: Reply, *, title: Title) -> None:
        await self.post_now(reply, title)

    async def stop(self, reply: Reply, wanted: Wanted) -> None:
        await self._listed(reply, wanted, self._confirm_stop)

    async def _confirm_stop(self, reply: Reply, item: WatchlistItem) -> None:
        reply.talk.title = from_watchlist(item)
        label, question = _stop_texts(item)
        await reply.say(
            f"{question} What is in the library stays.",
            view=ActView(
                ActButton(
                    label,
                    partial(self._stop, item=item),
                    once=True,
                    style=discord.ButtonStyle.danger,
                )
            ),
        )

    async def _stop(self, reply: Reply, *, item: WatchlistItem) -> None:
        done = await self._client.remove_from_watchlist(item.media_type, item.tmdb_id)
        await reply.say(
            f"**{_name(item)}** is off the list. What is in the library stays."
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
        await self._at_once(reply, wanted, KEEP_POSTED_LABEL, self.pause_item)

    async def resume(self, reply: Reply, wanted: Wanted) -> None:
        """Asks: a title with news only may never have been meant to be added."""
        await self._listed(reply, wanted, self._confirm_resume)

    async def _confirm_resume(self, reply: Reply, item: WatchlistItem) -> None:
        reply.talk.title = from_watchlist(item)
        if not is_updates_only(item):
            await self._show(reply, item=item)
            return
        button = ActButton(
            ADD_LABEL,
            partial(self.resume_item, item=item),
            once=True,
            style=discord.ButtonStyle.primary,
        )
        what = f" ({start_text(item.follow.start)})" if item.follow is not None else ""
        await reply.say(f"Add **{_name(item)}** to the library{what}?", view=ActView(button))

    async def check(self, reply: Reply, wanted: Wanted) -> None:
        await self._at_once(reply, wanted, "Check now", self.check_item)

    async def pause_item(self, reply: Reply, *, item: WatchlistItem) -> None:
        await self._change(reply, item, self._client.pause_follow, _POSTED_TEXT)

    async def resume_item(self, reply: Reply, *, item: WatchlistItem) -> None:
        try:
            await self._change(reply, item, self._client.resume_follow, _ADDED_AGAIN_TEXT)
        except RefusedError:
            # Changing the level is for admins; anyone may add the title themselves.
            await self._change(reply, item, partial(self._add_as_chosen, item), _ADDED_AGAIN_TEXT)

    async def _add_as_chosen(
        self, item: WatchlistItem, media_type: MediaType, tmdb_id: int
    ) -> WatchlistItem | None:
        request: FollowRequest | MovieFollowRequest
        if item.follow is not None:
            chosen = item.follow.model_dump(include=set(FollowRequest.model_fields) - {"level"})
            request = FollowRequest.model_validate({**chosen, "level": FollowLevel.DOWNLOAD})
        elif item.movie is not None:
            request = MovieFollowRequest(quality=item.movie.quality, level=FollowLevel.DOWNLOAD)
        else:
            return None
        return await self._client.follow(media_type, tmdb_id, request)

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
            await reply.say("The check failed. Please try again.")
        elif result.submitted:
            names = as_text(", ".join(result.submitted))
            await reply.say(f"**{_name(item)}**: adding {names}.")
        else:
            await reply.say(_NOTHING_NEW_TEXT.format(name=_name(item)))
