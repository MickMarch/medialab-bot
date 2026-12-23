import discord

from medialab_bot.client import OrchestratorClient
from medialab_bot.embeds import storage_embed, transfers_embed


class StatusActions:
    def __init__(self, client: OrchestratorClient) -> None:
        self._client = client

    async def transfers(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        response = await self._client.get_transfers()

        if response is None:
            await interaction.followup.send("Failed to fetch transfers.")
            return

        if not response.transfers.data:
            await interaction.followup.send("No active transfers.")
            return

        await interaction.followup.send(embed=transfers_embed(response))

    async def storage(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        response = await self._client.get_storage()

        if response is None:
            await interaction.followup.send("Failed to fetch storage info.")
            return

        await interaction.followup.send(embed=storage_embed(response))

    async def stop_seeding(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        response = await self._client.stop_seeding()

        if response is None:
            await interaction.followup.send("Failed to stop seeding.")
            return

        await interaction.followup.send(response.message)
