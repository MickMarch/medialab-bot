"""What is in Jellyfin, and deleting from it: a title, a season, an episode or a file."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from pathlib import PureWindowsPath

import discord
from medialab_contracts import (
    LibraryDeleteRequest,
    LibraryDeletionPlan,
    LibraryFile,
    LibrarySelection,
    LibraryTitle,
    MediaType,
)

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.client import RefusedError
from medialab_bot.constants import COMING_UP
from medialab_bot.embeds import title_embed, title_list_embed
from medialab_bot.format import as_text, format_size, shorten
from medialab_bot.phrases import Wanted
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.titles import Title, from_library
from medialab_bot.views.base import Act, ActButton, ActView, Option, Reply

NOT_IN_LIBRARY_TEXT = "**{name}** is not in the library."
NOTHING_OF_THAT_MESSAGE = "There is nothing of that to delete."
NOTHING_DELETED_MESSAGE = "Nothing was deleted."
CONFIRM_TIMEOUT_SECONDS = 60.0
DONE_WITH_LABEL = "We're done with this"
_TELL_ADMIN_TEXT = "If nobody needs the title anymore, tell them."
_EMPTY = "The library is empty."
_WHAT_TO_DELETE = "Delete what of **{name}**? You see exactly what goes before anything happens."
_MAX_LISTED_FILES = 15
# So that the whole plan fits in one message.
_MAX_FILE_NAME_LENGTH = 90
_HEADINGS = {
    None: "In the library",
    MediaType.MOVIE: "Movies in the library",
    MediaType.SHOW: "Shows in the library",
}


def _details(item: LibraryTitle) -> str:
    parts = [item.media_type.value]
    if item.episode_count:
        parts.append(f"{item.episode_count} episodes")
    parts += filter(None, [item.resolution, format_size(item.size_bytes)])
    if len(item.paths) > 1:
        parts.append(f"{len(item.paths)} versions")
    return " - ".join(parts)


def _name(item: LibraryTitle) -> str:
    return as_text(from_library(item).name)


def _file_name(path: str) -> str:
    # Understands both kinds of slash, whatever the bot runs on.
    return PureWindowsPath(path).name


def plan_text(plan: LibraryDeletionPlan) -> str:
    """The plan as the person must see it before confirming."""
    count = len(plan.files)
    scope = Title(
        media_type=plan.media_type,
        tmdb_id=plan.tmdb_id,
        title=plan.title,
        season=plan.season,
        episode=plan.episode,
    ).name
    torrent = ", and its torrent" if plan.torrent else ""
    lines = [
        f"Delete **{as_text(scope)}**: {count} file{'' if count == 1 else 's'}, "
        f"{format_size(plan.size_bytes)}{torrent}. **This cannot be undone.**"
    ]
    lines += [
        f"- `{shorten(_file_name(path), _MAX_FILE_NAME_LENGTH)}`"
        for path in plan.files[:_MAX_LISTED_FILES]
    ]
    if count > _MAX_LISTED_FILES:
        lines.append(f"- and {count - _MAX_LISTED_FILES} more")
    if plan.following:
        lines.append("What you delete is not added again by itself.")
    return "\n".join(lines)


type Then = Callable[[], discord.ui.Item]


def _with(then: Then | None, act: Act) -> Act:
    if then is None:
        return act

    async def act_then(reply: Reply) -> None:
        reply.search_instead(then)
        await act(reply)

    return act_then


class LibraryActions(Part):
    async def _titles(
        self, reply: Reply, media_type: MediaType | None = None
    ) -> list[LibraryTitle] | None:
        """None once the person was told that nobody answers."""
        response = await self._client.list_library()
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return None
        return [t for t in response.titles if media_type in (None, t.media_type)]

    async def show_all(self, reply: Reply, media_type: MediaType | None = None) -> None:
        titles = await self._titles(reply, media_type)
        if titles is None:
            return
        if not titles:
            await reply.say(_EMPTY)
            return
        titles.sort(key=lambda item: item.title.casefold())
        size = format_size(sum(item.size_bytes for item in titles))
        await self._offer(reply, titles, f"{_HEADINGS[media_type]}: {len(titles)}, {size}")

    async def _offer(self, reply: Reply, titles: Sequence[LibraryTitle], heading: str) -> None:
        await reply.offer(
            "",
            [
                Option(
                    label=from_library(item).name,
                    details=_details(item),
                    act=partial(self.card, item=item),
                    title=from_library(item),
                )
                for item in titles
            ],
            embed=title_list_embed(heading, [f"**{_name(i)}** - {_details(i)}" for i in titles]),
            placeholder="Choose a title...",
        )

    async def card(self, reply: Reply, *, item: LibraryTitle) -> None:
        title = from_library(item)
        reply.talk.title = title
        buttons: list[discord.ui.Item] = []
        if item.tmdb_id is not None:
            buttons.append(ActButton("Title", partial(self._title_card, title=title)))
            if title.is_show:
                buttons.append(ActButton("Episodes", partial(self._episodes, title=title)))
        buttons.append(
            ActButton(
                "Delete...", partial(self._pick_part, item=item), style=discord.ButtonStyle.danger
            )
        )
        embed = title_embed(title.name, None, overview=_details(item))
        embed.set_footer(text="Ready to watch")
        await reply.say(embed=embed, view=ActView(*buttons))

    async def _title_card(self, reply: Reply, *, title: Title) -> None:
        await self._actions.titles.card(reply, title)

    async def _episodes(self, reply: Reply, *, title: Title) -> None:
        await self._actions.episodes.overview(reply, title)

    async def owned(
        self, reply: Reply, wanted: Wanted, *, nothing: str = NOT_IN_LIBRARY_TEXT
    ) -> None:
        titles = await self._titles(reply)
        if titles is None:
            return
        await self._actions.titles.find_among(
            reply,
            wanted,
            titles,
            from_library,
            lambda reply, item: self._owned(reply, item, wanted),
            nothing=nothing,
            details=_details,
        )

    async def _owned(self, reply: Reply, item: LibraryTitle, wanted: Wanted) -> None:
        title = from_library(item).narrowed(wanted)
        if title.season is not None and title.tmdb_id is not None:
            await self._actions.episodes.overview(reply, title)
        else:
            await self.card(reply, item=item)

    async def delete(self, reply: Reply, wanted: Wanted) -> None:
        titles = await self._titles(reply)
        if titles is None:
            return

        # "Delete it" after "season 2" means the season, not the whole show. Read
        # now: asking which title is meant replaces the list it points into.
        settled = self._actions.titles.settled(reply, wanted)

        async def act(reply: Reply, item: LibraryTitle) -> None:
            title = settled or from_library(item).narrowed(wanted)
            reply.talk.title = title
            if title.season is None:
                await self._pick_part(reply, item=item, episode=title.episode)
            else:
                await self._pick_file(reply, item=item, season=title.season, episode=title.episode)

        await self._actions.titles.find_among(
            reply,
            wanted,
            titles,
            from_library,
            act,
            nothing=NOT_IN_LIBRARY_TEXT,
            details=_details,
        )

    async def _files(self, reply: Reply, item: LibraryTitle) -> list[LibraryFile] | None:
        response = await self._client.library_files(item.item_id)
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return None
        return response.files

    async def _pick_part(
        self, reply: Reply, *, item: LibraryTitle, episode: int | None = None
    ) -> None:
        """All of it, or one of its versions or seasons. With only an episode
        named, the episodes of that number."""
        files = await self._files(reply, item)
        if files is None:
            return
        if episode is not None:
            of_that_number = [f for f in files if f.episode == episode]
            if of_that_number:
                await self._offer_parts(
                    reply, item, self._file_options(item, of_that_number), episode=episode
                )
            else:
                await reply.say(NOTHING_OF_THAT_MESSAGE)
            return
        whole = LibrarySelection(item_id=item.item_id)
        if item.media_type is MediaType.MOVIE:
            parts = self._file_options(item, files)
            all_of_it = "All versions"
        else:
            seasons = sorted({f.season for f in files if f.season is not None})
            parts = [
                Option(
                    label=f"Season {season}",
                    details=self._sum([f for f in files if f.season == season]),
                    act=partial(self._pick_episode, item=item, season=season, files=files),
                    number=season,
                )
                for season in seasons
            ]
            all_of_it = "The whole show"
        if len(parts) <= 1 and item.media_type is MediaType.MOVIE:
            await self._plan(reply, selection=whole)
            return
        everything = Option(
            label=all_of_it, details=self._sum(files), act=partial(self._plan, selection=whole)
        )
        await self._offer_parts(reply, item, [everything, *parts])

    async def _offer_parts(
        self,
        reply: Reply,
        item: LibraryTitle,
        parts: Sequence[Option],
        season: int | None = None,
        episode: int | None = None,
    ) -> None:
        title = replace(from_library(item), season=season, episode=episode)
        await reply.offer(
            _WHAT_TO_DELETE.format(name=as_text(title.name)),
            parts,
            placeholder="Choose what to delete...",
        )

    @staticmethod
    def _sum(files: Sequence[LibraryFile]) -> str:
        size = format_size(sum(file.size_bytes for file in files))
        return f"{len(files)} file{'' if len(files) == 1 else 's'}, {size}"

    def _file_options(self, item: LibraryTitle, files: Sequence[LibraryFile]) -> list[Option]:
        return [
            Option(
                label=_file_name(file.path),
                details=" - ".join(filter(None, [file.resolution, format_size(file.size_bytes)])),
                act=partial(
                    self._plan,
                    selection=LibrarySelection(
                        item_id=item.item_id,
                        season=file.season,
                        episode=file.episode,
                        path=file.path,
                    ),
                ),
                number=file.episode,
            )
            for file in files
        ]

    async def _pick_episode(
        self, reply: Reply, *, item: LibraryTitle, season: int, files: Sequence[LibraryFile]
    ) -> None:
        inside = [file for file in files if file.season == season]
        whole = Option(
            label="The whole season",
            details=self._sum(inside),
            act=partial(
                self._plan, selection=LibrarySelection(item_id=item.item_id, season=season)
            ),
        )
        await self._offer_parts(reply, item, [whole, *self._file_options(item, inside)], season)

    async def _pick_file(
        self, reply: Reply, *, item: LibraryTitle, season: int, episode: int | None
    ) -> None:
        """A season or an episode that was named, which can have several versions."""
        selection = LibrarySelection(item_id=item.item_id, season=season, episode=episode)
        if episode is not None:
            files = await self._files(reply, item)
            if files is None:
                return
            same = [f for f in files if (f.season, f.episode) == (season, episode)]
            if len(same) > 1:
                everything = Option(
                    label="All versions",
                    details=self._sum(same),
                    act=partial(self._plan, selection=selection),
                )
                await self._offer_parts(
                    reply, item, [everything, *self._file_options(item, same)], season, episode
                )
                return
        await self._plan(reply, selection=selection)

    async def _plan(
        self, reply: Reply, *, selection: LibrarySelection, then: Then | None = None
    ) -> None:
        """What would go, with the red button. Nothing is deleted here. ``then`` makes
        a button that goes under whatever becomes of it."""
        try:
            plan = await self._client.library_deletion_plan(selection)
        except RefusedError as refused:
            # Whoever may not delete tells an admin instead, about the whole title.
            tell = partial(self._done_with, item_id=selection.item_id)
            await reply.say(
                f"{refused} {_TELL_ADMIN_TEXT}",
                view=ActView(ActButton(DONE_WITH_LABEL, tell, once=True)),
            )
            return
        if plan is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        if plan.refused:
            await reply.say(f"This cannot be deleted: {plan.refused}")
            return
        if not plan.files:
            await reply.say(NOTHING_OF_THAT_MESSAGE)
            return
        buttons = [
            ActButton(
                "Delete",
                _with(then, partial(self._delete, plan=plan, stop_following=False)),
                once=True,
                style=discord.ButtonStyle.danger,
            )
        ]
        if plan.following and plan.season is None and plan.path is None:
            buttons.append(
                ActButton(
                    "Delete, and stop adding new episodes"
                    if plan.media_type is MediaType.SHOW
                    else f"Delete, and remove from {COMING_UP}",
                    _with(then, partial(self._delete, plan=plan, stop_following=True)),
                    once=True,
                    style=discord.ButtonStyle.danger,
                )
            )
        buttons.append(ActButton("Keep it", _with(then, self._keep), once=True))
        await reply.say(plan_text(plan), view=ActView(*buttons, timeout=CONFIRM_TIMEOUT_SECONDS))

    async def plan(
        self, reply: Reply, selection: LibrarySelection, *, then: Then | None = None
    ) -> None:
        if then is not None:
            reply.search_instead(then)
        await self._plan(reply, selection=selection, then=then)

    async def done_with(self, reply: Reply, wanted: Wanted) -> None:
        """A title that is not needed anymore, as a whole unless a part was named."""
        if wanted.season is not None:
            await self.delete(reply, wanted)
            return
        titles = await self._titles(reply)
        if titles is None:
            return
        await self._actions.titles.find_among(
            reply,
            wanted,
            titles,
            from_library,
            lambda reply, item: self.plan(reply, LibrarySelection(item_id=item.item_id)),
            nothing=NOT_IN_LIBRARY_TEXT,
            details=_details,
        )

    async def _done_with(self, reply: Reply, *, item_id: str) -> None:
        """Only a button leads here."""
        result = await self._client.done_with(item_id)
        if result is None:
            await reply.say(NO_ANSWER_MESSAGE)
        else:
            detail = result.detail if isinstance(result, GatewayError) else result.text
            await reply.say(as_text(detail))

    @staticmethod
    async def _keep(reply: Reply) -> None:
        await reply.say(NOTHING_DELETED_MESSAGE)

    async def _delete(
        self, reply: Reply, *, plan: LibraryDeletionPlan, stop_following: bool
    ) -> None:
        """Only the red button leads here."""
        await reply.busy(f"Deleting **{as_text(plan.title)}**...")
        result = await self._client.delete_from_library(
            LibraryDeleteRequest(
                item_id=plan.item_id,
                season=plan.season,
                episode=plan.episode,
                path=plan.path,
                fingerprint=plan.fingerprint,
                stop_following=stop_following,
            )
        )
        if isinstance(result, GatewayError):
            await reply.say(result.detail)
        elif result is None:
            await reply.say(
                "medialab did not answer, so it is not certain what was deleted. "
                "Look at the library before you try again."
            )
        else:
            await reply.say(
                f"Deleted **{as_text(result.title)}**: {result.files_removed} "
                f"file{'' if result.files_removed == 1 else 's'}, "
                f"{format_size(result.bytes_freed)} free again."
            )
