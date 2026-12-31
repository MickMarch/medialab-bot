"""The loop that collects, sends and reports private messages, and keeps the list
of approved people fresh.

The gateway owns the wording and the tracking; the bot only says what Discord did.
Spec: docs/specs/media-notices.md in the workspace.
"""

import logging
from collections.abc import Callable

import discord
from discord.ext import commands, tasks
from medialab_contracts import NoticeResult, PendingNotice

from medialab_bot.client import OrchestratorClient
from medialab_bot.delivery import deliver
from medialab_bot.door import Door

logger = logging.getLogger(__name__)


class NotificationsCog(commands.Cog):
    def __init__(
        self,
        bot: commands.Bot,
        client: OrchestratorClient,
        door: Door,
        view_of: Callable[[PendingNotice], discord.ui.View | None],
        poll_seconds: float,
    ) -> None:
        self._bot = bot
        self._client = client
        self._door = door
        self._view_of = view_of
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
            await self._door.refresh()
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
                self._unreported[notice.id] = await deliver(self._bot, notice, self._view_of)
        await self._report()

    async def _report(self) -> None:
        results = list(self._unreported.values())
        if results and await self._client.report_notice_results(results):
            self._unreported = {}
