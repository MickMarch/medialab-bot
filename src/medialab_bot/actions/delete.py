import discord

from medialab_bot.client import OrchestratorClient
from medialab_bot.constants import DISCORD_SELECT_MAX_OPTIONS
from medialab_bot.views.delete import DeleteSelectView

_DELETED_STATUS = "DELETED"


class DeleteActions:
    def __init__(self, client: OrchestratorClient) -> None:
        self._client = client

    async def delete(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        response = await self._client.list_jobs()

        if response is None:
            await interaction.followup.send("Failed to fetch jobs.")
            return

        candidates = [j for j in response.jobs if j.status != _DELETED_STATUS][
            :DISCORD_SELECT_MAX_OPTIONS
        ]
        if not candidates:
            await interaction.followup.send("Nothing to delete.")
            return

        await interaction.followup.send(
            "Three steps: pick a download, review exactly what would be removed, then press "
            "the red **Delete** button. Nothing is touched before that button.",
            view=DeleteSelectView(self._client, candidates),
        )
