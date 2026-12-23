"""Someone who writes to the bot and presses what it shows, without Discord."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord

from medialab_bot.actions import Actions
from medialab_bot.conversation import Conversation
from medialab_bot.memory import Memory
from medialab_bot.tally import Tally
from medialab_bot.views.base import FAILED_MESSAGE


class Shown:
    """One message of the bot, as it looks after its last edit."""

    def __init__(self, parts: dict[str, Any]) -> None:
        self.content = ""
        self.embed: discord.Embed | None = None
        self.view: discord.ui.View | None = None
        self._apply(parts)

    def _apply(self, parts: dict[str, Any]) -> None:
        for name, value in parts.items():
            assert name in ("content", "embed", "view"), name
            setattr(self, name, value)
        # What Discord refuses.
        assert self.content or self.embed is not None or self.view is not None
        assert len(self.content or "") <= 2000
        if self.embed is not None:
            assert len(self.embed) <= 6000
        if self.view is not None:
            assert len(self.view.to_components()) <= 5

    async def edit(self, **parts: Any) -> None:
        self._apply(parts)

    @property
    def text(self) -> str:
        embed = self.embed
        shown = [self.content or ""]
        if embed is not None:
            shown += [embed.title or "", embed.description or "", embed.footer.text or ""]
            shown += [f"{field.name} {field.value}" for field in embed.fields]
        return "\n".join(shown)

    @property
    def _items(self) -> list[discord.ui.Item]:
        return self.view.children if self.view is not None else []

    @property
    def buttons(self) -> list[str]:
        return [i.label or "" for i in self._items if isinstance(i, discord.ui.Button)]

    @property
    def options(self) -> list[str]:
        return [
            option.label
            for item in self._items
            if isinstance(item, discord.ui.Select)
            for option in item.options
        ]

    def button(self, label: str) -> discord.ui.Button:
        found = [i for i in self._items if isinstance(i, discord.ui.Button) and i.label == label]
        assert found, f"no button {label!r} in {self.buttons}"
        return found[0]

    def select(self, label: str) -> tuple[discord.ui.Select, str]:
        for item in self._items:
            if isinstance(item, discord.ui.Select):
                for option in item.options:
                    if label in option.label:
                        return item, option.value
        raise AssertionError(f"no option {label!r} in {self.options}")


class Person:
    def __init__(
        self,
        client: MagicMock,
        config: MagicMock,
        *,
        user_id: int = 1,
        memory: Memory | None = None,
        approved: bool = True,
        tally: Tally | None = None,
    ) -> None:
        self.shown: list[Shown] = []
        self.user_id = user_id
        self.memory = memory or Memory()
        self.tally = tally or Tally()
        self.door = MagicMock()
        self.door.is_approved = AsyncMock(return_value=approved)
        self.door.brush_off.return_value = "Go away."
        self.actions = Actions(client, config)
        self._conversation = Conversation(self.door, self.actions, self.memory, self.tally)
        self.reply = AsyncMock()

    async def _send(self, content: str = "", **parts: Any) -> Shown:
        message = Shown({"content": content, **parts})
        self.shown.append(message)
        return message

    @property
    def last(self) -> Shown:
        return self.shown[-1]

    async def write(self, text: str) -> Shown:
        message = MagicMock()
        message.type = discord.MessageType.default
        message.author.bot = False
        message.author.id = self.user_id
        message.content = text
        message.guild = None
        message.channel = MagicMock(spec=discord.DMChannel)
        message.channel.send = self._send
        message.reply = self.reply
        await self._conversation.handle(message, None)
        assert not self.shown or FAILED_MESSAGE not in self.last.text, "see the log"
        return self.last

    def _interaction(self, on: Shown) -> MagicMock:
        answered: list[str] = []
        interaction = MagicMock()
        interaction.user.id = self.user_id
        interaction.client.memory = self.memory
        interaction.response.is_done = lambda: bool(answered)
        interaction.response.defer = AsyncMock(side_effect=lambda: answered.append("defer"))

        async def edit_message(**parts: Any) -> None:
            answered.append("edit")
            await on.edit(**parts)

        interaction.response.edit_message = edit_message

        async def send_modal(form: Any) -> None:
            answered.append("form")
            assert len(form.title) <= 45 and all(len(i.label) <= 45 for i in form.children)
            self.form = form

        interaction.response.send_modal = send_modal
        interaction.followup.send = self._send
        self.answered = answered
        return interaction

    async def press(self, label: str, *, on: Shown | None = None) -> Shown:
        message = on or self.last
        await message.button(label).callback(self._interaction(message))
        assert len(self.answered) == 1, "Discord wants exactly one answer to a press"
        return self.last

    async def fill(self, text: str) -> Shown:
        """Send the form that the last button opened."""
        self.form.line._value = text
        await self.form.on_submit(self._interaction(self.last))
        assert len(self.answered) == 1, "Discord wants exactly one answer to a form"
        return self.last

    async def pick(self, label: str, *, on: Shown | None = None) -> Shown:
        message = on or self.last
        select, value = message.select(label)
        select._values = [value]
        await select.callback(self._interaction(message))
        assert len(self.answered) == 1, "Discord wants exactly one answer to a pick"
        return self.last
