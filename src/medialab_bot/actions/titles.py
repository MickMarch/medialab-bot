"""Which title is meant, and its card with everything that can be done with it."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from functools import partial

import discord
from medialab_contracts import Video

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part, TitleAct
from medialab_bot.constants import (
    ADD_LABEL,
    ADD_MORE_LABEL,
    ADDING_TEXT,
    CHOOSE_LABEL,
    KEEP_POSTED_LABEL,
)
from medialab_bot.embeds import follow_marker, title_embed
from medialab_bot.format import as_text
from medialab_bot.matching import among, find_titles, the_one
from medialab_bot.phrases import Wanted, as_title
from medialab_bot.releases import (
    ALL_BUTTONS,
    SHOWTIMES_LABEL,
    MovieButtons,
    movie_buttons,
    showtimes_url,
)
from medialab_bot.titles import Title
from medialab_bot.views.base import ActButton, ActView, Option, Reply

NO_TITLE_YET_MESSAGE = "Which title? Write its name too, for example `add dune`."
NO_SEASONS_IN_A_MOVIE_TEXT = "**{name}** is a movie, so it has no seasons. Write the show's name."
NOTHING_FOUND_TEXT = "Nothing found for **{name}**. Try another spelling."
WHICH_ONE_TEXT = "Which one?"
LOOK_IT_UP_LABEL = "Search for it"
CHOOSE_TITLE_PLACEHOLDER = "Choose a title..."
_YOUTUBE_URL = "https://www.youtube.com/watch?v={key}"
_NO_TRAILER_TEXT = "TMDB has no trailer for **{name}**."


class TitleActions(Part):
    async def find(self, reply: Reply, wanted: Wanted, act: TitleAct | None = None) -> bool:
        """Settle which title is meant, then ``act`` on it; without one, show what
        was found. False when nothing was."""
        settled = self._from_talk(reply, wanted, or_as_title=act is None)
        if settled is not None:
            option, title = settled
            if act is None and option is not None:
                await option.named(reply)
            elif title is None:
                await self.ask_for_name(reply)
            elif not title.is_show and (wanted.season, wanted.episode) != (None, None):
                await reply.say(NO_SEASONS_IN_A_MOVIE_TEXT.format(name=as_text(title.name)))
            else:
                await (act or self.card)(reply, title)
            return True

        await reply.busy(f"Searching for **{as_text(wanted.text)}**...")
        titles = await find_titles(self._client, wanted)
        if titles is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return True
        titles = [title.narrowed(wanted) for title in titles]
        if not titles:
            if act is not None:
                await reply.say(NOTHING_FOUND_TEXT.format(name=as_text(wanted.text)))
            return False
        is_open = act is None and wanted.season is None and wanted.year is None
        one = None if is_open and len(titles) > 1 else the_one(titles, wanted)
        if one is not None:
            await (act or self.card)(reply, one)
            return True
        heading = f"Results for **{as_text(wanted.text)}**:" if is_open else WHICH_ONE_TEXT
        await self.offer(reply, titles, act, heading)
        return True

    @staticmethod
    def _from_talk(
        reply: Reply, wanted: Wanted, *, or_as_title: bool = False
    ) -> tuple[Option | None, Title | None] | None:
        """The option and title that "it", "2" or "the first one" mean; None when
        the message names a title itself. "It" and "1917" are titles too."""
        talk = reply.talk
        if wanted.refers_back:
            is_only_it = wanted.season is None and wanted.episode is None
            if or_as_title and is_only_it:
                return None
            return None, talk.title.narrowed(wanted) if talk.title is not None else None
        if wanted.position is None or not talk.options:
            return None
        options = talk.options
        numbered = [o for o in options if o.number is not None]
        if wanted.is_number and numbered:
            same = [o for o in numbered if o.number == wanted.position]
            if len(same) != 1:
                return None
            option = same[0]
        else:
            if wanted.position < 0 and numbered:
                # The last season, not what is offered below the seasons.
                options = numbered
            index = wanted.position - 1 if wanted.position > 0 else wanted.position
            if not -len(options) <= index < len(options):
                return None
            option = options[index]
        return option, option.title.narrowed(wanted) if option.title is not None else None

    @staticmethod
    async def ask_for_name(reply: Reply) -> None:
        await reply.say(NO_TITLE_YET_MESSAGE)

    def meant[T](
        self, reply: Reply, wanted: Wanted, items: Sequence[T], as_title: Callable[[T], Title]
    ) -> tuple[list[T] | None, str]:
        """Those that ``wanted`` can mean and what to call it; None instead of
        them when it refers to a title nobody mentioned."""
        settled = self._from_talk(reply, wanted)
        if settled is None:
            found = [
                item
                for item in among(items, wanted, as_title)
                if as_title(item).covers(wanted.season, wanted.episode)
            ]
            return found, wanted.called
        _, title = settled
        if title is None:
            return None, wanted.called
        if not title.is_show and (wanted.season, wanted.episode) != (None, None):
            return [], f"{title.name}, {wanted.text}"
        return [
            item
            for item in items
            if (known := as_title(item)).is_same_as(title)
            and known.covers(title.season, title.episode)
        ], title.name

    def settled(self, reply: Reply, wanted: Wanted) -> Title | None:
        """The title "it" or "the second one" means, with its season and episode."""
        found = self._from_talk(reply, wanted)
        return found[1] if found is not None else None

    async def find_among[T](
        self,
        reply: Reply,
        wanted: Wanted,
        items: Sequence[T],
        as_title: Callable[[T], Title],
        act: Callable[[Reply, T], Awaitable[None]],
        *,
        nothing: str,
        details: Callable[[T], str] | None = None,
    ) -> None:
        """Like ``find``, in a list medialab has. ``nothing`` may hold ``{name}``."""
        found, name = self.meant(reply, wanted, items, as_title)
        if found is None:
            await self.ask_for_name(reply)
            return
        if len(found) == 1:
            await act(reply, found[0])
            return
        if not found:
            known = self.settled(reply, wanted)
            look = ActButton(LOOK_IT_UP_LABEL, partial(self._look_up, wanted=wanted, title=known))
            await reply.say(nothing.format(name=as_text(name)), view=ActView(look))
            return
        await reply.offer(
            WHICH_ONE_TEXT,
            [
                Option(
                    label=as_title(item).name,
                    details=details(item) if details else as_title(item).details,
                    act=partial(self._act_on, item=item, act=act),
                    title=as_title(item),
                )
                for item in found
            ],
        )

    @staticmethod
    async def _act_on[T](
        reply: Reply, *, item: T, act: Callable[[Reply, T], Awaitable[None]]
    ) -> None:
        await act(reply, item)

    async def _look_up(self, reply: Reply, *, wanted: Wanted, title: Title | None) -> None:
        if title is not None and title.tmdb_id is not None:
            await self.card(reply, title)
            return
        if title is not None:
            wanted = as_title(title.title).wanted or wanted
        if not await self.find(reply, wanted):
            await reply.say(NOTHING_FOUND_TEXT.format(name=as_text(wanted.called)))

    async def offer(
        self,
        reply: Reply,
        titles: Sequence[Title],
        act: TitleAct | None,
        heading: str,
        *,
        embed: discord.Embed | None = None,
        buttons: Sequence[discord.ui.Item] = (),
    ) -> None:
        await reply.offer(
            heading,
            [
                Option(
                    label=title.name,
                    details=title.details,
                    act=partial(self._on_title, title=title, act=act or self.card),
                    title=title,
                )
                for title in titles[: self._config.select_max_results]
            ],
            embed=embed,
            buttons=buttons,
            placeholder=CHOOSE_TITLE_PLACEHOLDER,
        )

    @staticmethod
    async def _on_title(reply: Reply, *, title: Title, act: TitleAct) -> None:
        await act(reply, title)

    async def card(self, reply: Reply, title: Title) -> None:
        reply.talk.title = title = await self._described(title)
        actions = self._actions

        def button(
            label: str,
            act: TitleAct,
            style: discord.ButtonStyle = discord.ButtonStyle.secondary,
        ) -> ActButton:
            return ActButton(label, partial(self._on_title, title=title, act=act), style=style)

        fitting = await self._fitting(title)
        is_being_added = await actions.downloads.is_being_added(title)
        is_whole_show = title.is_show and title.season is None
        buttons: list[discord.ui.Item] = []
        if self._can_add(title) and not is_being_added:
            if is_whole_show:
                add = actions.watchlist.add
            else:
                add = actions.downloads.one_tap if fitting.one_tap else actions.watchlist.add_now
            buttons.append(
                ActButton(
                    ADD_MORE_LABEL if is_whole_show and title.in_library else ADD_LABEL,
                    partial(self._on_title, title=title, act=add),
                    # A second press of an old card would download it twice.
                    once=not is_whole_show,
                    style=discord.ButtonStyle.primary,
                )
            )
        if fitting.choose:
            buttons.append(button(CHOOSE_LABEL, actions.downloads.choose))
        if title.is_followed:
            buttons.append(
                button("Options", actions.watchlist.options, style=discord.ButtonStyle.success)
            )
        elif fitting.follow and not title.in_library:
            buttons.append(
                ActButton(
                    KEEP_POSTED_LABEL,
                    partial(self._on_title, title=title, act=actions.watchlist.post_now),
                    once=True,
                )
            )
        if fitting.showtimes:
            buttons.append(discord.ui.Button(label=SHOWTIMES_LABEL, url=showtimes_url(title.title)))
        buttons += [button("Cast", self.cast), button("Trailer", self.trailer)]
        if title.is_show:
            buttons.append(button("Episodes", actions.episodes.overview))
        state = ADDING_TEXT.capitalize() if is_being_added else ""
        embed = title_embed(
            title.name,
            None,
            overview="\n\n".join(filter(None, (state, fitting.dates, title.overview))),
            poster_path=title.poster_path,
        )
        embed.set_footer(text=title.details)
        await reply.say(embed=embed, view=ActView(*buttons))

    @staticmethod
    def _can_add(title: Title) -> bool:
        """One season or episode always; the whole title when it is not added yet."""
        if title.is_show and title.season is not None:
            return True
        is_owned_movie = title.in_library and not title.is_show
        return not is_owned_movie and not title.is_downloaded_automatically

    async def _fitting(self, title: Title) -> MovieButtons:
        """A movie in the library is not offered as a new one."""
        if title.is_show or title.tmdb_id is None:
            return ALL_BUTTONS
        if title.in_library:
            return MovieButtons(one_tap=False, follow=False)
        return movie_buttons(await self._client.movie_release(title.tmdb_id), title.year)

    async def _described(self, title: Title) -> Title:
        """Jobs and the library know a title by little more than its name, and a
        list only knows that a name is shared when the other show is in it."""
        is_known = bool(title.overview or title.poster_path)
        if title.tmdb_id is None or (is_known and (title.country or not title.is_show)):
            return title
        detail = await self._client.title_detail(title.media_type, title.tmdb_id)
        if detail is None:
            return title
        if is_known:
            return replace(title, country=detail.country)
        return replace(
            title,
            title=detail.title,
            year=detail.year,
            country=detail.country or title.country,
            overview=detail.overview,
            poster_path=detail.poster_path,
            rating=detail.vote_average,
            in_library=title.in_library or detail.in_library,
            marker=follow_marker(detail.follow_level) if detail.on_watchlist else title.marker,
        )

    async def cast(self, reply: Reply, title: Title) -> None:
        reply.talk.title = title
        await self._actions.people.cast(reply, title)

    async def trailer(self, reply: Reply, title: Title) -> None:
        reply.talk.title = title
        found: list[Video] = []
        if title.tmdb_id is not None:
            response = await self._client.videos(title.media_type, title.tmdb_id, title.season)
            if response is None:
                await reply.say(NO_ANSWER_MESSAGE)
                return
            found = response.videos
        if not found:
            await reply.say(_NO_TRAILER_TEXT.format(name=as_text(title.name)))
            return
        await reply.say(f"{as_text(found[0].name)}\n{_YOUTUBE_URL.format(key=found[0].key)}")
