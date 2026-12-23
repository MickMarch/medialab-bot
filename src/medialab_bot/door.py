"""The one place that decides whether the bot talks to someone.

Every message and every button press passes here before anything else happens.
"""

import asyncio
import logging

import discord
from medialab_contracts import BOT_NAME_MAX_LENGTH, BotPersonSeenRequest, BotPersonState

from medialab_bot.brush_off import BrushOff
from medialab_bot.client import OrchestratorClient

logger = logging.getLogger(__name__)

type Person = discord.User | discord.Member


class Door:
    def __init__(self, client: OrchestratorClient, brush_off: BrushOff) -> None:
        self._client = client
        self._brush_off = brush_off
        # The last list the gateway gave, for when it does not answer. Empty
        # until it has answered once, so nobody gets in on a guess.
        self._approved: set[int] = set()
        self._asking: dict[int, asyncio.Task[bool]] = {}

    async def refresh(self) -> None:
        response = await self._client.get_bot_people()
        if response is not None:
            self._approved = {
                int(person.discord_user_id)
                for person in response.people
                if person.state is BotPersonState.APPROVED
            }

    def knows(self, user_id: int) -> bool:
        """Whether this person is on the last list, for what is not worth a question."""
        return user_id in self._approved

    async def is_approved(self, user: Person) -> bool:
        """Ask the gateway, which also notes that this person wrote. Someone who
        was just brushed off is not worth another question."""
        if user.id not in self._approved and self._brush_off.is_resting(user.id):
            return False
        # Messages that arrive together share one question.
        asking = self._asking.get(user.id)
        if asking is None:
            asking = asyncio.create_task(self._ask(user))
            self._asking[user.id] = asking
            asking.add_done_callback(lambda _: self._asking.pop(user.id, None))
        return await asyncio.shield(asking)

    async def _ask(self, user: Person) -> bool:
        person = await self._client.note_bot_person(
            user.id,
            BotPersonSeenRequest(
                username=user.name[:BOT_NAME_MAX_LENGTH],
                display_name=user.display_name[:BOT_NAME_MAX_LENGTH],
            ),
        )
        if person is None:
            return user.id in self._approved
        if person.state is BotPersonState.APPROVED:
            self._approved.add(user.id)
            return True
        self._approved.discard(user.id)
        return False

    def brush_off(self, user: Person) -> str | None:
        """A rude line, or None when this person just had one."""
        return self._brush_off.line_for(user.id)

    async def admits(self, interaction: discord.Interaction) -> bool:
        """Whether a button press may go on; anyone else is brushed off here."""
        if interaction.guild_id is None and await self.is_approved(interaction.user):
            return True
        line = self.brush_off(interaction.user)
        if line is None:
            await interaction.response.defer()
        else:
            await interaction.response.send_message(line)
        return False
