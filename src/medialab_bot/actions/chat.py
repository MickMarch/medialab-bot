"""Clearing the private chat. Discord lets the bot delete only its own messages
there, and only one at a time."""

import logging
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

import discord

from medialab_bot.actions.part import Part
from medialab_bot.views.base import ActButton, ActView, Reply

if TYPE_CHECKING:
    from medialab_bot.actions import Actions

logger = logging.getLogger(__name__)

_THE_OTHERS = "What you wrote stays: Discord lets only you delete that."
NOTHING_TO_CLEAR_MESSAGE = f"There is nothing of mine here to delete. {_THE_OTHERS}"
NOT_READ_MESSAGE = "Discord did not show me our messages, so nothing was deleted. Try again soon."
CLEARING_MESSAGE = "Deleting my messages, one at a time. With many of them this takes a while."
ALREADY_CLEARING_MESSAGE = "I am still deleting them."
_COUNTING_MESSAGE = "Counting my messages."
_QUESTION = "Delete my {count} here? This cannot be undone. {others}"
_DONE = "Deleted {count}. This note goes away by itself."
_STOPPED = "Discord stopped me after {count}. Write `clear chat` again for the rest."
_BUTTON_LABEL = "Delete {count}"
_NOTE_SECONDS = 15.0


def _counted(count: int) -> str:
    return f"{count} message{'' if count == 1 else 's'}"


class ChatActions(Part):
    def __init__(self, actions: "Actions") -> None:
        super().__init__(actions)
        self._clearing: set[int] = set()

    async def ask_clear(self, reply: Reply) -> None:
        await reply.busy(_COUNTING_MESSAGE)
        try:
            count = len([message async for message in _own_messages(reply)])
        except discord.HTTPException as error:
            logger.warning("Could not read a private chat: Discord said %s", error.status)
            await reply.say(NOT_READ_MESSAGE)
            return
        if not count:
            await reply.say(NOTHING_TO_CLEAR_MESSAGE)
            return
        await reply.say(
            _QUESTION.format(count=_counted(count), others=_THE_OTHERS),
            view=ActView(
                ActButton(
                    _BUTTON_LABEL.format(count=_counted(count)),
                    self.clear,
                    once=True,
                    style=discord.ButtonStyle.danger,
                )
            ),
        )

    async def clear(self, reply: Reply) -> None:
        """Only a button leads here. What is sent after the press stays."""
        if reply.user_id in self._clearing:
            await reply.say(ALREADY_CLEARING_MESSAGE)
            return
        self._clearing.add(reply.user_id)
        try:
            await self._clear(reply)
        finally:
            self._clearing.discard(reply.user_id)

    @staticmethod
    async def _clear(reply: Reply) -> None:
        # The lists it could refer to are about to go.
        reply.talk.forget()
        # Not an answer to the press: Discord allows changing those for minutes only.
        note = await reply.place.channel.send(CLEARING_MESSAGE)
        deleted = 0
        try:
            async for message in _own_messages(reply):
                try:
                    await message.delete()
                except discord.NotFound:
                    continue
                deleted += 1
        except discord.HTTPException as error:
            logger.warning("Stopped clearing a private chat: Discord said %s", error.status)
            await note.edit(content=_STOPPED.format(count=_counted(deleted)))
            return
        logger.info("Cleared %d messages from a private chat", deleted)
        await note.edit(content=_DONE.format(count=_counted(deleted)), delete_after=_NOTE_SECONDS)


async def _own_messages(reply: Reply) -> AsyncIterator[discord.Message]:
    """Newest first, those from before the message or press that asked."""
    place = reply.place
    async for message in place.channel.history(limit=None, before=discord.Object(place.asked_by)):
        # The only bot in a private chat is this one.
        if message.author.bot:
            yield message
