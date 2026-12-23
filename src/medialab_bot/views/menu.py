"""The menu, and the small questions behind some of its buttons."""

from collections.abc import Callable, Coroutine, Sequence
from typing import TYPE_CHECKING, Any

import discord
from medialab_contracts import MediaType

from medialab_bot.views.base import PrivateView

if TYPE_CHECKING:
    from medialab_bot.actions import Actions

type Press = Callable[[discord.Interaction], Coroutine[Any, Any, None]]
type Choice = tuple[str, Press]

MENU_TEXT = "Write a title to search for it, or pick one:"
OPEN_MENU_LABEL = "Menu"
_ID_PREFIX = "menu:"
_OPEN_MENU_ID = f"{_ID_PREFIX}open"
_BUTTONS_PER_ROW = 4

_WHICH_TYPE = "Movies or shows?"
_WHICH_JOBS = "Which jobs?"
_MESSAGES_QUESTION = "Get a message here when new media is ready?"


class _PressButton(discord.ui.Button):
    def __init__(self, press: Press, **options: Any) -> None:
        super().__init__(**options)
        self._press = press

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._press(interaction)


class ChoiceView(PrivateView):
    """One button per answer."""

    def __init__(self, choices: Sequence[Choice]) -> None:
        super().__init__()
        for label, press in choices:
            self.add_item(_PressButton(press, label=label))


def _ask(question: str, choices: Sequence[Choice]) -> Press:
    async def press(interaction: discord.Interaction) -> None:
        await interaction.response.send_message(question, view=ChoiceView(choices))

    return press


def _menu_choices(actions: "Actions") -> list[Choice]:
    discover, jobs = actions.discover, actions.jobs

    def popular(media_type: MediaType) -> Press:
        return lambda interaction: discover.popular(interaction, media_type)

    def watchlist(media_type: MediaType | None) -> Press:
        return lambda interaction: discover.watchlist(interaction, media_type)

    def list_jobs(status: str | None) -> Press:
        return lambda interaction: jobs.jobs(interaction, status)

    return [
        (
            "Popular",
            _ask(
                _WHICH_TYPE,
                [("Movies", popular(MediaType.MOVIE)), ("Shows", popular(MediaType.SHOW))],
            ),
        ),
        (
            "Watchlist",
            _ask(
                _WHICH_TYPE,
                [
                    ("Movies", watchlist(MediaType.MOVIE)),
                    ("Shows", watchlist(MediaType.SHOW)),
                    ("Both", watchlist(None)),
                ],
            ),
        ),
        ("Downloads", actions.status.transfers),
        (
            "Jobs",
            _ask(
                _WHICH_JOBS,
                [
                    ("Latest", list_jobs(None)),
                    ("Downloading", list_jobs("DOWNLOADING")),
                    ("Need attention", list_jobs("NEEDS_ATTENTION")),
                    ("Failed", list_jobs("FAILED")),
                    ("Done", list_jobs("DONE")),
                ],
            ),
        ),
        ("Storage", actions.status.storage),
        ("Stop seeding", actions.status.stop_seeding),
        ("Delete", actions.delete.delete),
        (
            "Messages on/off",
            _ask(
                _MESSAGES_QUESTION,
                [
                    ("On", actions.messages.turn_on),
                    ("Off", actions.messages.turn_off),
                ],
            ),
        ),
    ]


class MenuView(PrivateView):
    """Never expires, and works after a restart: its buttons have fixed ids."""

    def __init__(self, actions: "Actions") -> None:
        super().__init__(timeout=None)
        for position, (label, press) in enumerate(_menu_choices(actions)):
            self.add_item(
                _PressButton(
                    press,
                    label=label,
                    custom_id=f"{_ID_PREFIX}{label.casefold()}",
                    row=position // _BUTTONS_PER_ROW,
                )
            )


class OpenMenuButton(discord.ui.Button):
    def __init__(self, actions: "Actions") -> None:
        super().__init__(label=OPEN_MENU_LABEL, custom_id=_OPEN_MENU_ID)
        self._actions = actions

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(MENU_TEXT, view=MenuView(self._actions))


class OpenMenuView(PrivateView):
    def __init__(self, actions: "Actions") -> None:
        super().__init__(timeout=None)
        self.add_item(OpenMenuButton(actions))
