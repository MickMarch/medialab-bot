"""What needs somebody, one item after the other. The gateway words each item and
says what can be done about it."""

from collections.abc import Callable
from functools import partial

import discord
from medialab_contracts import (
    ATTENTION_CHOICES,
    AttentionAction,
    AttentionItem,
    AttentionKind,
    LibrarySelection,
    attention_label,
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

type _Seen = frozenset[str]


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
        await self._next(reply, seen=frozenset())

    async def _next(self, reply: Reply, *, seen: _Seen, skipped: int = 0, before: str = "") -> None:
        """The first item that was not seen yet, with its buttons. ``before`` is what
        became of the last one."""
        items = await self._client.attention()
        if items is None:
            await reply.say("\n".join(filter(None, [before, NO_ANSWER_MESSAGE])))
            return
        left = [item for item in items if item.id not in seen]
        if not left:
            end = _THAT_WAS_ALL if seen else NOTHING_MESSAGE
            if skipped:
                them = "it" if skipped == 1 else "them"
                end = f"{end} {_SKIPPED_TEXT.format(count=skipped, them=them)}"
            await reply.say("\n".join(filter(None, [before, end])))
            return
        item = left[0]
        if (title := _title(item)) is not None:
            reply.talk.title = title
        go_on = partial(self._next, seen=seen | {item.id})
        buttons: list[discord.ui.Item] = [
            self._button(item, action, seen, skipped) for action in item.actions
        ]
        if item.kind is AttentionKind.NEW_PERSON:
            buttons.append(ActButton("Website", self._actions.status.website))
        buttons.append(ActButton("Skip", partial(go_on, skipped=skipped + 1), once=True))
        buttons.append(ActButton("Stop", self._stop, once=True))
        text = f"**{len(items) - len(left) + 1} of {len(items)}** - {as_text(item.text)}"
        await reply.say("\n".join(filter(None, [before, text])), view=ActView(*buttons))

    def _button(
        self, item: AttentionItem, action: AttentionAction, seen: _Seen, skipped: int
    ) -> ActButton:
        style = discord.ButtonStyle.secondary
        if action in _FINAL:
            style = discord.ButtonStyle.danger
        elif action is item.actions[0]:
            style = discord.ButtonStyle.primary
        act = partial(self._do, item=item, action=action, seen=seen, skipped=skipped)
        return ActButton(attention_label(action, item.admin), act, once=True, style=style)

    async def _do(
        self,
        reply: Reply,
        *,
        item: AttentionItem,
        action: AttentionAction,
        seen: _Seen,
        skipped: int,
    ) -> None:
        """Only a button leads here."""
        dealt_with = seen | {item.id}
        title = _title(item)
        if action in ATTENTION_CHOICES and not await self._is_open(item, action):
            await self._next(reply, seen=seen, skipped=skipped, before=_TAKEN_CARE_OF)
            return
        if action is AttentionAction.CHOOSE_VERSION and title is not None:
            reply.search_instead(self._next_button(dealt_with, skipped))
            await self._actions.downloads.versions(
                reply, title, redo_job_id=item.job_id, note=_REPLACES_NOTE if item.job_id else ""
            )
            return
        if action is AttentionAction.DELETE and item.item_id is not None:
            go_on = self._next_button(dealt_with, skipped)
            selection = LibrarySelection(item_id=item.item_id)
            await self._actions.library.plan(reply, selection, then=go_on)
            return
        await reply.busy(_BUSY_MESSAGE)
        result = await self._client.deal_with(item.id, action)
        if result is None:
            # It may have worked: whatever is still open is shown again.
            reply.search_instead(self._next_button(seen, skipped))
            await reply.say(NO_ANSWER_MESSAGE)
        elif isinstance(result, GatewayError):
            # It is shown again if it is still there.
            await self._next(reply, seen=seen, skipped=skipped, before=as_text(result.detail))
        else:
            await self._next(reply, seen=dealt_with, skipped=skipped, before=as_text(result.text))

    async def _is_open(self, item: AttentionItem, action: AttentionAction) -> bool:
        """The button can be old. Without an answer the gateway refuses it later."""
        items = await self._client.attention()
        return items is None or any(i.id == item.id and action in i.actions for i in items)

    def _next_button(self, seen: _Seen, skipped: int) -> Callable[[], discord.ui.Item]:
        go_on = partial(self._next, seen=seen, skipped=skipped)
        return lambda: ActButton("Next", go_on)

    @staticmethod
    async def _stop(reply: Reply) -> None:
        await reply.say(STOPPED_MESSAGE)
