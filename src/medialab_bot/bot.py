"""The Discord client: no commands, only messages and buttons."""

import logging

import discord
from discord.ext import commands

from medialab_bot.actions import Actions
from medialab_bot.brush_off import BrushOff
from medialab_bot.client import OrchestratorClient
from medialab_bot.cogs.notifications import NotificationsCog
from medialab_bot.config import AppConfig
from medialab_bot.conversation import Conversation
from medialab_bot.door import Door
from medialab_bot.memory import Memory
from medialab_bot.tally import Tally
from medialab_bot.views.menu import MenuView, OpenMenuView

logger = logging.getLogger(__name__)


class MedialabBot(commands.Bot):
    def __init__(self, client: OrchestratorClient, config: AppConfig) -> None:
        # The library's own help command would list what the bot does to anyone.
        super().__init__(
            command_prefix=commands.when_mentioned,
            help_command=None,
            intents=discord.Intents.default(),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self._client = client
        self._config = config
        self.door = Door(client, BrushOff())
        self.actions = Actions(client, config)
        self.memory = Memory()
        self._tally = Tally()
        self._conversation = Conversation(self.door, self.actions, self.memory, self._tally)

    async def setup_hook(self) -> None:
        # Known by their ids, so the menu in an old message works after a restart.
        self.add_view(MenuView(self.actions, timeout=None))
        self.add_view(OpenMenuView(self.actions))
        await self.add_cog(
            NotificationsCog(
                self,
                self._client,
                self.door,
                lambda: MenuView(self.actions),
                self._config.notice_poll_seconds,
            )
        )
        await self._remove_commands()

    async def _remove_commands(self) -> None:
        """Discord lists registered commands to everyone who shares a server
        with the bot, so there must be none, here or in private messages."""
        for guild in (None, discord.Object(id=self._config.discord_guild_id)):
            try:
                await self.tree.sync(guild=guild)
            except discord.HTTPException as error:
                # Private messages work regardless, so this must not stop the bot.
                logger.error(
                    "Old commands may still be visible in Discord, could not remove them (%s): %s",
                    "server" if guild else "everywhere",
                    error,
                )

    async def close(self) -> None:
        self._tally.log()
        await super().close()

    async def on_message(self, message: discord.Message, /) -> None:
        await self._conversation.handle(message, self.user)
