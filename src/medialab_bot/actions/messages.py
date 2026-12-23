"""Turning the media-ready messages on and off."""

import discord

from medialab_bot.client import OrchestratorClient

ON_MESSAGE = "Messages are on. You will get one here when new media is ready."
OFF_MESSAGE = "Messages are off."
GATEWAY_FAILED_MESSAGE = "medialab did not answer, so nothing was changed. Try again soon."


class MessagesActions:
    def __init__(self, client: OrchestratorClient) -> None:
        self._client = client

    async def turn_on(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        done = await self._client.turn_notices_on(interaction.user.id)
        await interaction.followup.send(ON_MESSAGE if done else GATEWAY_FAILED_MESSAGE)

    async def turn_off(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        done = await self._client.turn_notices_off(interaction.user.id)
        await interaction.followup.send(OFF_MESSAGE if done else GATEWAY_FAILED_MESSAGE)
