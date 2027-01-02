"""What needs somebody, one after the other. The gateway words each item and says what
can be done about it. What is stuck for the same reason comes together."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from functools import partial

import discord
from medialab_contracts import (
    ATTENTION_CHOICES,
    STUCK_LABELS,
    AttentionAction,
    AttentionItem,
    AttentionKind,
    AttentionResult,
    LibrarySelection,
    OptionsSearch,
    OptionsSearchRequest,
    SearchOption,
    attention_label,
    shared_actions,
)

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.format import as_text
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.titles import Title
from medialab_bot.views.base import ActButton, ActView, Reply

NOTHING_MESSAGE = "Nothing needs you right now."
STOPPED_MESSAGE = "Okay. Write `attention` to go on."
_THAT_WAS_ALL = "That was everything."
_SKIPPED_TEXT = "You skipped {count}; write `attention` to see {them} again."
_TAKEN_CARE_OF = "Already taken care of."
_BUSY_MESSAGE = "One moment..."
_REPLACES_NOTE = "\n**What you pick replaces the failed download.**"
_FINAL = frozenset(
    {
        AttentionAction.GIVE_UP,
        AttentionAction.DECLINE,
        AttentionAction.DELETE,
        AttentionAction.WRONG_SHOW,
    }
)

_CODES_SHOWN = 10
_GOES_ON_TEXT = "It goes on by itself. Coming Up on the website says what came of it."
_ARRIVED_TEXT = (
    "Look for other copies of {count} downloads of {title}?"
    " What arrived of them so far is deleted once another copy is found."
)
_OPTIONS_TEXT = (
    "Search again for {count} of {title}, and also accept this?"
    " You see what was found before anything starts."
)
_SEARCH_OPTIONS = (
    ("Lower quality", [SearchOption.LOWER_QUALITY]),
    ("Fewer sharers", [SearchOption.FEWER_SHARERS]),
    ("Both", list(SearchOption)),
)
_SEARCHES_TEXT = "Write `attention` in a few minutes to see what was found."
_GIVE_UP_TEXT = "Give up on {count} downloads of {title}? They are not looked for anymore."


@dataclass(frozen=True)
class _Way:
    """How far somebody is with the list."""

    seen: frozenset[str] = frozenset()
    alone: frozenset[str] = frozenset()
    """What is asked about by itself, although others are stuck for the same reason."""
    skipped: int = 0
    is_search_seen: bool = False

    def past(self, items: list[AttentionItem]) -> "_Way":
        return replace(self, seen=self.seen | {item.id for item in items})

    def skip(self, items: list[AttentionItem]) -> "_Way":
        return replace(self.past(items), skipped=self.skipped + 1)

    def one_by_one(self, items: list[AttentionItem]) -> "_Way":
        return replace(self, alone=self.alone | {item.id for item in items})


def _together(items: list[AttentionItem], way: _Way) -> list[list[AttentionItem]]:
    """Each by itself, except for what one answer is enough for."""
    groups: dict[object, list[AttentionItem]] = {}
    for item in items:
        is_alone = not item.tmdb_id or item.reason is None or item.id in way.alone
        key = item.id if is_alone else (item.media_type, item.tmdb_id, item.reason)
        groups.setdefault(key, []).append(item)
    return [
        part
        for group in groups.values()
        for part in ([group] if shared_actions(group) else [[item] for item in group])
    ]


def _codes(items: list[AttentionItem]) -> str:
    """``S6 E1, S6 E2 and 13 more``."""
    codes = [
        f"S{item.season}" + (f" E{item.episode}" if item.episode is not None else "")
        for item in items
        if item.season is not None
    ]
    left = len(codes) - len(codes[:_CODES_SHOWN])
    return ", ".join(codes[:_CODES_SHOWN]) + (f" and {left} more" if left else "")


def _loses_something(items: list[AttentionItem], action: AttentionAction) -> bool:
    return action is AttentionAction.TRY_ANOTHER and any(item.progress for item in items)


def _title(item: AttentionItem) -> Title | None:
    if item.media_type is None:
        return None
    return Title(
        media_type=item.media_type,
        tmdb_id=item.tmdb_id or None,
        title=item.title,
        year=item.year,
        country=item.country,
        season=item.season,
        episode=item.episode,
    )


class AttentionActions(Part):
    async def start(self, reply: Reply) -> None:
        await self._next(reply, way=_Way())

    async def _next(self, reply: Reply, *, way: _Way, before: str = "") -> None:
        """The first that was not seen yet, with its buttons. ``before`` is what
        became of the last one."""
        response = await self._client.attention()
        if response is None:
            await reply.say("\n".join(filter(None, [before, NO_ANSWER_MESSAGE])))
            return
        if response.search is not None and not way.is_search_seen:
            seen = replace(way, is_search_seen=True)
            await self._found(reply, response.search, way=seen, before=before)
            return
        items = response.items
        left = _together([item for item in items if item.id not in way.seen], way)
        past = _together([item for item in items if item.id in way.seen], way)
        if not left:
            end = _THAT_WAS_ALL if way.seen else NOTHING_MESSAGE
            if way.skipped:
                them = "it" if way.skipped == 1 else "them"
                end = f"{end} {_SKIPPED_TEXT.format(count=way.skipped, them=them)}"
            await reply.say("\n".join(filter(None, [before, end])))
            return
        group = left[0]
        item = group[0]
        if (title := _title(item)) is not None:
            reply.talk.title = title
        if len(group) > 1:
            text, buttons = self._group(group, way)
        else:
            text = as_text(item.text)
            buttons = [self._button(item, action, way) for action in item.actions]
        those = [one for one in group if AttentionAction.TRY_ANOTHER in one.actions]
        if response.can_search and response.search is None and those and item.tmdb_id:
            other = partial(self._other_options, items=those, way=way)
            buttons.append(ActButton("Other options", other, once=True))
        if item.kind is AttentionKind.NEW_PERSON:
            buttons.append(ActButton("Website", self._actions.status.website))
        buttons.append(ActButton("Skip", partial(self._next, way=way.skip(group)), once=True))
        buttons.append(ActButton("Stop", self._stop, once=True))
        text = f"**{len(past) + 1} of {len(past) + len(left)}** - {text}"
        await reply.say("\n".join(filter(None, [before, text])), view=ActView(*buttons))

    def _group(self, group: list[AttentionItem], way: _Way) -> tuple[str, list[discord.ui.Item]]:
        item = group[0]
        reason = STUCK_LABELS[item.reason] if item.reason else ""
        text = f"{as_text(item.title)}: {reason}, {len(group)} downloads. {_codes(group)}".rstrip()
        buttons: list[discord.ui.Item] = []
        for action in shared_actions(group):
            those = [one for one in group if action in one.actions]
            count = "all" if len(those) == len(group) else str(len(those))
            is_final = action in _FINAL
            style = discord.ButtonStyle.danger if is_final else discord.ButtonStyle.secondary
            if not buttons and not is_final:
                style = discord.ButtonStyle.primary
            act = (
                self._ask_first if is_final or _loses_something(those, action) else self._do_several
            )
            buttons.append(
                ActButton(
                    f"{attention_label(action, item.admin)} ({count})",
                    partial(act, group=group, action=action, way=way),
                    once=True,
                    style=style,
                )
            )
        alone = partial(self._next, way=way.one_by_one(group))
        return text, [*buttons, ActButton("One by one", alone, once=True)]

    async def _other_options(self, reply: Reply, *, items: list[AttentionItem], way: _Way) -> None:
        buttons = [
            ActButton(label, partial(self._look, items=items, options=options, way=way), once=True)
            for label, options in _SEARCH_OPTIONS
        ]
        buttons.append(ActButton("Back", partial(self._next, way=way), once=True))
        text = _OPTIONS_TEXT.format(count=len(items), title=as_text(items[0].title))
        await reply.say(text, view=ActView(*buttons))

    async def _look(
        self,
        reply: Reply,
        *,
        items: list[AttentionItem],
        options: list[SearchOption],
        way: _Way,
    ) -> None:
        media_type = items[0].media_type
        if media_type is None:
            return
        request = OptionsSearchRequest(item_ids=[item.id for item in items], options=options)
        call = self._client.search_with_options(media_type, items[0].tmdb_id, request)
        done = replace(way.past(items), is_search_seen=True)
        await self._go_on_after(reply, call, way=way, done=done, more=_SEARCHES_TEXT)

    async def _found(self, reply: Reply, search: OptionsSearch, *, way: _Way, before: str) -> None:
        """Comes before the list: it is what somebody is waiting for."""
        buttons: list[discord.ui.Item] = []
        count = len(search.found)
        if count and not search.is_running:
            label = "Get it" if count == 1 else f"Get these {count}"
            get = partial(self._get_found, search=search, way=way)
            buttons.append(ActButton(label, get, once=True, style=discord.ButtonStyle.primary))
        forget = partial(self._forget_found, search=search, way=way)
        buttons.append(ActButton("End the search", forget, once=True))
        buttons.append(ActButton("Next", partial(self._next, way=way), once=True))
        text = f"{as_text(search.title)}: {search.text}. {search.details}".rstrip()
        await reply.say("\n".join(filter(None, [before, text])), view=ActView(*buttons))

    async def _get_found(self, reply: Reply, *, search: OptionsSearch, way: _Way) -> None:
        """Only a button leads here."""
        call = self._client.accept_found(search.media_type, search.tmdb_id, search.id)
        sent = {copy.item_id for copy in search.found if copy.item_id is not None}
        done = replace(way, seen=way.seen | sent)
        await self._go_on_after(reply, call, way=way, done=done, more=_GOES_ON_TEXT)

    async def _forget_found(self, reply: Reply, *, search: OptionsSearch, way: _Way) -> None:
        call = self._client.forget_search(search.media_type, search.tmdb_id)
        await self._go_on_after(reply, call, way=way, done=way)

    async def _go_on_after(
        self,
        reply: Reply,
        call: Awaitable[AttentionResult | GatewayError | None],
        *,
        way: _Way,
        done: _Way,
        more: str = "",
    ) -> None:
        """``done`` is how far it is when that worked."""
        await reply.busy(_BUSY_MESSAGE)
        result = await call
        if result is None:
            # It may have worked: whatever is still open is shown again.
            reply.search_instead(self._next_button(way))
            await reply.say(NO_ANSWER_MESSAGE)
        elif isinstance(result, GatewayError):
            await self._next(reply, way=way, before=as_text(result.detail))
        else:
            await self._next(reply, way=done, before=f"{as_text(result.text)} {more}".rstrip())

    async def _ask_first(
        self, reply: Reply, *, group: list[AttentionItem], action: AttentionAction, way: _Way
    ) -> None:
        """A wrong tap would end all of them, or throw away what arrived."""
        count = sum(action in item.actions for item in group)
        go_on = partial(self._do_several, group=group, action=action, way=way)
        danger = discord.ButtonStyle.danger
        yes = ActButton(f"{attention_label(action)} ({count})", go_on, once=True, style=danger)
        back = ActButton("Back", partial(self._next, way=way), once=True)
        asked = _GIVE_UP_TEXT if action in _FINAL else _ARRIVED_TEXT
        text = asked.format(count=count, title=as_text(group[0].title))
        await reply.say(text, view=ActView(yes, back))

    async def _do_several(
        self, reply: Reply, *, group: list[AttentionItem], action: AttentionAction, way: _Way
    ) -> None:
        """Only a button leads here."""
        media_type = group[0].media_type
        if media_type is None:
            return
        those = [item for item in group if action in item.actions]
        ids = [item.id for item in those]
        call = self._client.deal_with_several(media_type, group[0].tmdb_id, ids, action)
        # What does not offer this answer is still asked about.
        await self._go_on_after(reply, call, way=way, done=way.past(those), more=_GOES_ON_TEXT)

    def _button(self, item: AttentionItem, action: AttentionAction, way: _Way) -> ActButton:
        style = discord.ButtonStyle.secondary
        if action in _FINAL:
            style = discord.ButtonStyle.danger
        elif action is item.actions[0]:
            style = discord.ButtonStyle.primary
        act = partial(self._do, item=item, action=action, way=way)
        return ActButton(attention_label(action, item.admin), act, once=True, style=style)

    async def _do(
        self,
        reply: Reply,
        *,
        item: AttentionItem,
        action: AttentionAction,
        way: _Way,
    ) -> None:
        """Only a button leads here."""
        dealt_with = way.past([item])
        title = _title(item)
        if action in ATTENTION_CHOICES and not await self._is_open(item, action):
            await self._next(reply, way=way, before=_TAKEN_CARE_OF)
            return
        if action is AttentionAction.CHOOSE_VERSION and title is not None:
            reply.search_instead(self._next_button(dealt_with))
            await self._actions.downloads.versions(
                reply, title, redo_job_id=item.job_id, note=_REPLACES_NOTE if item.job_id else ""
            )
            return
        if action is AttentionAction.DELETE and item.item_id is not None:
            go_on = self._next_button(dealt_with)
            selection = LibrarySelection(item_id=item.item_id)
            await self._actions.library.plan(reply, selection, then=go_on)
            return
        await reply.busy(_BUSY_MESSAGE)
        result = await self._client.deal_with(item.id, action)
        if result is None:
            # It may have worked: whatever is still open is shown again.
            reply.search_instead(self._next_button(way))
            await reply.say(NO_ANSWER_MESSAGE)
        elif isinstance(result, GatewayError):
            # It is shown again if it is still there.
            await self._next(reply, way=way, before=as_text(result.detail))
        else:
            await self._next(reply, way=dealt_with, before=as_text(result.text))

    async def _is_open(self, item: AttentionItem, action: AttentionAction) -> bool:
        """The button can be old. Without an answer the gateway refuses it later."""
        response = await self._client.attention()
        return response is None or any(
            i.id == item.id and action in i.actions for i in response.items
        )

    def _next_button(self, way: _Way) -> Callable[[], discord.ui.Item]:
        go_on = partial(self._next, way=way)
        return lambda: ActButton("Next", go_on)

    @staticmethod
    async def _stop(reply: Reply) -> None:
        await reply.say(STOPPED_MESSAGE)
