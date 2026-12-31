"""The parts every answer is made of: views that ask the door first, buttons,
lists to pick from, and ``Reply``, which answers a message and a press alike."""

import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import discord

from medialab_bot.client import RefusedError, answer_for
from medialab_bot.constants import (
    DISCORD_BUTTON_MAX_LABEL_LENGTH,
    DISCORD_MESSAGE_MAX_LENGTH,
    DISCORD_SELECT_MAX_OPTIONS,
    DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH,
)
from medialab_bot.memory import Talk

if TYPE_CHECKING:
    from medialab_bot.titles import Title

logger = logging.getLogger(__name__)

# A private message stays on screen, so its buttons should not die within minutes.
VIEW_TIMEOUT_SECONDS = 3600.0
# A message holds five rows; one is left for buttons.
MAX_SELECTS = 4
MAX_OPTIONS = MAX_SELECTS * DISCORD_SELECT_MAX_OPTIONS
FAILED_MESSAGE = "Something went wrong here. Nothing more will happen; try again."

type Act = Callable[["Reply"], Awaitable[None]]


class PrivateView(discord.ui.View):
    def __init__(self, *, timeout: float | None = VIEW_TIMEOUT_SECONDS) -> None:
        super().__init__(timeout=timeout)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await interaction.client.door.admits(interaction)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item
    ) -> None:
        await say_it_failed(interaction, error)


async def say_it_failed(interaction: discord.Interaction, error: Exception) -> None:
    text = FAILED_MESSAGE
    if isinstance(error, RefusedError):
        text = str(error)
    else:
        logger.error("A button press failed", exc_info=error)
    try:
        await (await Reply.to(interaction)).say(text)
    except discord.HTTPException as refused:
        logger.warning("Could not say so either: Discord said %s", refused.status)


@dataclass(frozen=True)
class Option:
    """One entry of a list."""

    label: str
    act: Act
    details: str = ""
    by_text: Act | None = None
    """What naming it in a message does, when picking it already starts something."""
    title: "Title | None" = None
    """The title it stands for, so "follow the second one" works."""
    number: int | None = None
    """The season or episode it is, which "2" means before the second entry."""

    async def named(self, reply: "Reply") -> None:
        """Written about, not pressed: never starts anything."""
        await (self.by_text or self.act)(reply)


@dataclass(frozen=True)
class Place:
    """The private chat, and the id of the message or press that is answered."""

    channel: discord.DMChannel
    asked_by: int


class Reply:
    """Where an answer goes. ``busy`` posts a note that the next ``say`` replaces."""

    def __init__(
        self,
        send: Callable[..., Awaitable[Any]],
        talk: Talk,
        user_id: int,
        place: Place,
    ) -> None:
        # Nothing is answered without a Reply, so no call can miss who it is for.
        answer_for(user_id)
        self._send = send
        self.talk = talk
        self.user_id = user_id
        self.place = place
        self._otherwise: Callable[[], discord.ui.Item] | None = None
        self._note: Any = None

    @classmethod
    async def to(cls, interaction: discord.Interaction) -> "Reply":
        """For a press, which Discord wants acknowledged within three seconds."""
        if not interaction.response.is_done():
            await interaction.response.defer()
        talk = interaction.client.memory.of(interaction.user.id)
        place = Place(interaction.channel, interaction.id)
        return cls(interaction.followup.send, talk, interaction.user.id, place)

    async def run(self, act: Act) -> None:
        """Answers a press. A refusal takes the place of the note, if there is one."""
        try:
            await act(self)
        except RefusedError as refused:
            await self.say(str(refused))

    def search_instead(self, button: Callable[[], discord.ui.Item]) -> None:
        """Adds this button to the answer, whatever it turns out to be."""
        self._otherwise = button

    async def busy(self, text: str) -> None:
        if self._note is None or not await self._rewrite(self._note, content=text):
            self._note = await self._send(text)

    @staticmethod
    async def _rewrite(note: Any, **parts: Any) -> bool:
        """False when the person deleted the note, so the answer needs a new message."""
        try:
            await note.edit(**parts)
        except discord.NotFound:
            return False
        return True

    async def say(
        self,
        content: str = "",
        *,
        embed: discord.Embed | None = None,
        view: discord.ui.View | None = None,
    ) -> None:
        if self._otherwise is not None:
            view = view or PrivateView()
            try:
                view.add_item(self._otherwise())
            except ValueError:
                logger.debug("No room for the search button")
            self._otherwise = None
        # discord.py wants these left out, not None.
        parts: dict[str, Any] = {"content": content[:DISCORD_MESSAGE_MAX_LENGTH]}
        if embed is not None:
            parts["embed"] = embed
        if view is not None:
            parts["view"] = view
        note, self._note = self._note, None
        if note is None or not await self._rewrite(note, **parts):
            await self._send(**parts)

    async def offer(
        self,
        content: str,
        options: Sequence[Option],
        *,
        embed: discord.Embed | None = None,
        buttons: Sequence[discord.ui.Item] = (),
        placeholder: str = "Choose one...",
    ) -> None:
        """A list to pick from, by the menu or by writing "the second one"."""
        options = options[:MAX_OPTIONS]
        self.talk.now_about(options)
        view = PickView(options, placeholder)
        for button in buttons:
            view.add_item(button)
        await self.say(content, embed=embed, view=view)


class ActButton(discord.ui.Button):
    """Does one thing. A second press by the same person while it runs is ignored;
    with ``once`` the buttons are gone after the first."""

    def __init__(self, label: str, act: Act, *, once: bool = False, **options: Any) -> None:
        super().__init__(label=label[:DISCORD_BUTTON_MAX_LABEL_LENGTH], **options)
        self._act = act
        self._once = once
        self._running_for: set[int] = set()

    async def callback(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id
        if user_id in self._running_for:
            await interaction.response.defer()
            return
        self._running_for.add(user_id)
        try:
            if self._once:
                if self.view is not None:
                    self.view.stop()
                await interaction.response.edit_message(view=None)
            await (await Reply.to(interaction)).run(self._act)
        finally:
            if not self._once:
                self._running_for.discard(user_id)


class ActView(PrivateView):
    def __init__(
        self, *buttons: discord.ui.Item, timeout: float | None = VIEW_TIMEOUT_SECONDS
    ) -> None:
        super().__init__(timeout=timeout)
        for button in buttons:
            self.add_item(button)


class _PickMenu(discord.ui.Select):
    def __init__(self, options: Sequence[Option], placeholder: str) -> None:
        self._acts = {str(position): option for position, option in enumerate(options)}
        super().__init__(
            placeholder=placeholder,
            options=[
                discord.SelectOption(
                    label=option.label[:DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH] or "-",
                    value=value,
                    description=option.details[:DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH] or None,
                )
                for value, option in self._acts.items()
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await (await Reply.to(interaction)).run(self._acts[self.values[0]].act)


class PickView(PrivateView):
    """A menu holds 25 options, so a longer list gets several."""

    def __init__(self, options: Sequence[Option], placeholder: str) -> None:
        super().__init__()
        size = DISCORD_SELECT_MAX_OPTIONS
        for start in range(0, len(options), size):
            part = options[start : start + size]
            shown = placeholder
            if len(options) > size:
                shown = f"{placeholder} ({start + 1} to {start + len(part)})"
            self.add_item(_PickMenu(part, shown))
