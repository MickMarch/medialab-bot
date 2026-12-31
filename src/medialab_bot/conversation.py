"""What the bot does with a message: understand it and answer, or be rude."""

import logging

import discord
import httpx

from medialab_bot.actions import Actions
from medialab_bot.client import RefusedError
from medialab_bot.commands import Commands
from medialab_bot.door import Door
from medialab_bot.matching import titled_exactly
from medialab_bot.memory import Memory
from medialab_bot.phrases import Intent, Request, as_title, understand
from medialab_bot.tally import Tally
from medialab_bot.views.base import FAILED_MESSAGE, ActButton, Place, Reply
from medialab_bot.views.menu import MENU_TEXT, MenuView

logger = logging.getLogger(__name__)

# What the old commands started with; someone may still type one.
_COMMAND_PREFIX = "/"
MAX_LENGTH = 100
TOO_LONG_MESSAGE = "That is too long for me. Write only a title or a short phrase, or `help`."
SEARCH_INSTEAD_LABEL = 'Search "{text}" instead'
_WRITTEN_BY_A_PERSON = frozenset({discord.MessageType.default, discord.MessageType.reply})


class Conversation:
    def __init__(self, door: Door, actions: Actions, memory: Memory, tally: Tally) -> None:
        self._door = door
        self._actions = actions
        self._memory = memory
        self._tally = tally
        self._commands = Commands(actions)

    async def handle(self, message: discord.Message, bot_user: discord.ClientUser | None) -> None:
        if message.author.bot or message.type not in _WRITTEN_BY_A_PERSON:
            return
        try:
            # Asked of the channel: a server Discord has not loaded yet leaves
            # ``message.guild`` empty, just as a private message does.
            if not isinstance(message.channel, discord.DMChannel):
                # Rude to everyone there: being nice would show who may use it.
                if self._is_meant_for_the_bot(message, bot_user):
                    await self._brush_off(message)
            elif await self._door.is_approved(message.author):
                await self._answer(message, message.channel)
            else:
                await self._brush_off(message)
        except discord.HTTPException as error:
            logger.warning("Could not answer a message: Discord said %s", error.status)

    @staticmethod
    def _is_meant_for_the_bot(
        message: discord.Message, bot_user: discord.ClientUser | None
    ) -> bool:
        own_role = message.guild.self_role if message.guild is not None else None
        return (bot_user is not None and bot_user in message.mentions) or (
            own_role is not None and own_role in message.role_mentions
        )

    async def _brush_off(self, message: discord.Message) -> None:
        line = self._door.brush_off(message.author)
        if line is not None:
            await message.reply(line, mention_author=False)

    async def _answer(self, message: discord.Message, channel: discord.DMChannel) -> None:
        text = " ".join(message.content.split())
        reply = Reply(
            channel.send,
            self._memory.of(message.author.id),
            message.author.id,
            Place(channel, message.id),
        )
        if len(text) > MAX_LENGTH:
            await reply.say(TOO_LONG_MESSAGE)
            return
        if not text or text.startswith(_COMMAND_PREFIX):
            await reply.say(MENU_TEXT, view=MenuView(self._actions))
            return
        request = understand(text)
        try:
            if request.maybe_title and await titled_exactly(self._actions.client, request.text):
                # "Get Out" is a movie first; without such a title it is a command.
                request = as_title(request.text)
            elif request.intent is not Intent.FIND:
                reply.search_instead(lambda: self._search_instead(request))
            self._tally.note(await self._commands.run(reply, request))
        except RefusedError as refused:
            await reply.say(str(refused))
        except discord.HTTPException as error:
            if error.status != httpx.codes.BAD_REQUEST:
                raise
            # Discord refused the answer, not the person: something else may arrive.
            logger.exception("Discord did not take an answer")
            await reply.say(FAILED_MESSAGE)
        except Exception:
            # Silence would look as if the message was lost.
            logger.exception("A message could not be answered")
            await reply.say(FAILED_MESSAGE)

    def _search_instead(self, request: Request) -> discord.ui.Item:
        async def search(reply: Reply) -> None:
            await self._commands.run(reply, as_title(request.text))

        return ActButton(SEARCH_INSTEAD_LABEL.format(text=request.text), search)
