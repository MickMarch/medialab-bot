import discord

from medialab_bot.client import OrchestratorClient
from medialab_bot.embeds import jobs_embed
from medialab_bot.views.jobs import JobRetryView

_RETRYABLE_STATUSES = frozenset({"FAILED", "NEEDS_ATTENTION"})


class JobsActions:
    def __init__(self, client: OrchestratorClient) -> None:
        self._client = client

    async def jobs(self, interaction: discord.Interaction, status: str | None = None) -> None:
        await interaction.response.defer()
        response = await self._client.list_jobs(status=status)

        if response is None:
            await interaction.followup.send("Failed to fetch jobs.")
            return

        if not response.jobs:
            await interaction.followup.send("No jobs found.")
            return

        # Offer a retry control for any failed or flagged job in the result set. discord.py
        # rejects view=None (it expects a View or the param omitted entirely), so
        # only pass view when there is one.
        failed = [j for j in response.jobs if j.status in _RETRYABLE_STATUSES]
        kwargs: dict = {"embed": jobs_embed(response)}
        if failed:
            kwargs["view"] = JobRetryView(self._client, failed)
        await interaction.followup.send(**kwargs)
