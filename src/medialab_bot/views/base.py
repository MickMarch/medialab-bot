"""The base of every view: a press counts only from someone the bot talks to."""

import discord

# A private message stays on screen, so its buttons should not die within minutes.
VIEW_TIMEOUT_SECONDS = 3600.0


class PrivateView(discord.ui.View):
    def __init__(self, *, timeout: float | None = VIEW_TIMEOUT_SECONDS) -> None:
        super().__init__(timeout=timeout)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await interaction.client.door.admits(interaction)
