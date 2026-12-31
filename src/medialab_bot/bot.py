"""The Discord client: no commands, only messages and buttons."""

import logging

import discord
from discord.ext import commands
from medialab_contracts import PendingNotice

from medialab_bot.actions import Actions
from medialab_bot.brush_off import BrushOff
from medialab_bot.client import OrchestratorClient
from medialab_bot.cogs.notifications import NotificationsCog
from medialab_bot.config import AppConfig
from medialab_bot.constants import TRASH_EMOJI
from medialab_bot.conversation import Conversation
from medialab_bot.door import Door
from medialab_bot.memory import Memory
from medialab_bot.tally import Tally
from medialab_bot.views.menu import AttentionView, MenuView, OpenMenuView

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
        self.add_view(AttentionView(self.actions, timeout=None))
        await self.add_cog(
            NotificationsCog(
                self,
                self._client,
                self.door,
                self._view_of,
                self._config.notice_poll_seconds,
            )
        )
        await self._remove_commands()

    def _view_of(self, notice: PendingNotice) -> discord.ui.View | None:
        """The buttons under a message that the gateway sends."""
        if notice.show_attention:
            return AttentionView(self.actions)
        return MenuView(self.actions) if notice.show_menu else None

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

    async def on_raw_reaction_add(self, reaction: discord.RawReactionActionEvent, /) -> None:
        """A trash can on a message of the bot deletes it. Raw, because Discord names
        only the message, which may be older than this process."""
        if reaction.guild_id is not None or reaction.emoji.name not in TRASH_EMOJI:
            return
        # Nothing happens for a stranger: a reaction that works would tell them something.
        if self.user is None or not self.door.knows(reaction.user_id):
            return
        if reaction.message_author_id not in (None, self.user.id):
            return
        channel = self.get_partial_messageable(reaction.channel_id)
        try:
            await channel.get_partial_message(reaction.message_id).delete()
        except discord.NotFound:
            logger.debug("The message was already gone")
        except discord.HTTPException as error:
            logger.warning("Could not delete a message: Discord said %s", error.status)
