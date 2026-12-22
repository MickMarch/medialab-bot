"""/notifications: private messages when new media is ready, and the loop that
collects, sends and reports them.

The gateway owns the wording and the tracking; the bot only says what Discord did.
Spec: docs/specs/media-notices.md in the workspace.
"""

import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks
from medialab_contracts import NoticeResult

from medialab_bot.client import OrchestratorClient
from medialab_bot.delivery import deliver, refusal, send_private

logger = logging.getLogger(__name__)

WELCOME_MESSAGE = "You will get a message here when new media is ready."
ON_MESSAGE = "Messages are on. I just sent you one to check that they arrive."
BLOCKED_MESSAGE = (
    "I cannot send you private messages, so nothing was turned on. In Discord, open this "
    "server's Privacy Settings, allow direct messages, then run this again."
)
UNREACHABLE_MESSAGE = "Discord did not take my message, so nothing was turned on. Try again soon."
OFF_MESSAGE = "Messages are off."
GATEWAY_FAILED_MESSAGE = "medialab did not answer, so nothing was changed. Try again soon."


class NotificationsCog(commands.Cog):
    notifications = app_commands.Group(
        name="notifications", description="Private messages when new media is ready"
    )

    def __init__(self, bot: commands.Bot, client: OrchestratorClient, poll_seconds: float) -> None:
        self._bot = bot
        self._client = client
        # By message id, kept until the gateway has them, so a message Discord
        # accepted is not sent again only because the gateway was away.
        self._unreported: dict[int, NoticeResult] = {}
        self._poll.change_interval(seconds=poll_seconds)

    async def cog_load(self) -> None:
        self._poll.start()

    async def cog_unload(self) -> None:
        self._poll.cancel()

    @tasks.loop()
    async def _poll(self) -> None:
        # An error that escapes would stop the loop for good.
        try:
            await self.deliver_waiting()
        except Exception:
            logger.exception("Media-ready messages: this round failed, trying again")

    @_poll.before_loop
    async def _wait_for_login(self) -> None:
        await self._bot.wait_until_ready()

    async def deliver_waiting(self) -> None:
        await self._report()
        pending = await self._client.get_pending_notices()
        if pending is None:
            return
        for notice in pending.notices:
            # A report the gateway refuses must not hold up new messages.
            if notice.id not in self._unreported:
                self._unreported[notice.id] = await deliver(self._bot, notice)
        await self._report()

    async def _report(self) -> None:
        results = list(self._unreported.values())
        if results and await self._client.report_notice_results(results):
            self._unreported = {}

    @notifications.command(name="on", description="Message me when new media is ready")
    async def on(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await self._turn_on(interaction), ephemeral=True)

    async def _turn_on(self, interaction: discord.Interaction) -> str:
        user_id = interaction.user.id
        try:
            await send_private(self._bot, user_id, WELCOME_MESSAGE, nonce=str(interaction.id))
        except Exception as error:
            logger.warning("Welcome message not sent: %s", type(error).__name__)
            return BLOCKED_MESSAGE if refusal(error) is not None else UNREACHABLE_MESSAGE
        turned_on = await self._client.turn_notices_on(user_id)
        return ON_MESSAGE if turned_on else GATEWAY_FAILED_MESSAGE

    @notifications.command(name="off", description="Stop messaging me about new media")
    async def off(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        turned_off = await self._client.turn_notices_off(interaction.user.id)
        await interaction.followup.send(
            OFF_MESSAGE if turned_off else GATEWAY_FAILED_MESSAGE, ephemeral=True
        )
