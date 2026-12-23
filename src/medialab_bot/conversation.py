"""What the bot does with a message: search for a title, open the menu, or be rude."""

import logging

import discord

from medialab_bot.actions import Actions
from medialab_bot.door import Door
from medialab_bot.views.menu import MENU_TEXT, MenuView

logger = logging.getLogger(__name__)

MENU_WORDS = frozenset({"menu", "help", "hi", "hello", "hey", "start", "?"})
# What the old commands started with; someone may still type one.
_COMMAND_PREFIX = "/"
MAX_TITLE_LENGTH = 100
TOO_LONG_MESSAGE = "That is too long for a title. Write only the title, or `menu`."
_WRITTEN_BY_A_PERSON = frozenset({discord.MessageType.default, discord.MessageType.reply})


class Conversation:
    def __init__(self, door: Door, actions: Actions) -> None:
        self._door = door
        self._actions = actions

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
                await self._answer(message)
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

    async def _answer(self, message: discord.Message) -> None:
        text = " ".join(message.content.split())
        if not text or text.startswith(_COMMAND_PREFIX) or text.casefold() in MENU_WORDS:
            await message.channel.send(MENU_TEXT, view=MenuView(self._actions))
        elif len(text) > MAX_TITLE_LENGTH:
            await message.channel.send(TOO_LONG_MESSAGE)
        else:
            await self._actions.search.search(message.channel, text)
