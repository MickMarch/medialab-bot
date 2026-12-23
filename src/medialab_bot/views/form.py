"""One line to fill in, in a window that a button opens."""

from collections.abc import Awaitable, Callable
from typing import Any

import discord

from medialab_bot.views.base import VIEW_TIMEOUT_SECONDS, Reply, say_it_failed

type Fill = Callable[[Reply, str], Awaitable[None]]


class Form(discord.ui.Modal):
    def __init__(self, title: str, act: Fill, line: discord.ui.TextInput) -> None:
        super().__init__(title=title, timeout=VIEW_TIMEOUT_SECONDS)
        self._act = act
        self.line = line
        self.add_item(line)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await interaction.client.door.admits(interaction)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self._act(await Reply.to(interaction), self.line.value)

    async def on_error(self, interaction: discord.Interaction, error: Exception, *_: Any) -> None:
        await say_it_failed(interaction, error)


class FormButton(discord.ui.Button):
    def __init__(self, label: str, form: Callable[[], Form]) -> None:
        super().__init__(label=label)
        self._form = form

    async def callback(self, interaction: discord.Interaction) -> None:
        # The window has to be the first answer to the press.
        await interaction.response.send_modal(self._form())
