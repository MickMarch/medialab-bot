"""The menu. Its buttons keep working after a restart, so their ids are fixed."""

from collections.abc import Sequence
from functools import partial
from typing import TYPE_CHECKING

import discord
from medialab_contracts import MediaType

from medialab_bot.constants import COMING_UP
from medialab_bot.views.base import (
    VIEW_TIMEOUT_SECONDS,
    Act,
    ActButton,
    ActView,
    PrivateView,
    Reply,
)

if TYPE_CHECKING:
    from medialab_bot.actions import Actions

type Choice = tuple[str, Act]

MENU_TEXT = "Write what you want, or pick one. `help` shows what you can write."
OPEN_MENU_LABEL = "Menu"
_ID_PREFIX = "menu:"
_OPEN_MENU_ID = f"{_ID_PREFIX}open"
_BUTTONS_PER_ROW = 4
# Menus sent under an older name keep working.
_IDS_OF_RENAMED = {COMING_UP: "watchlist", "Release dates": "upcoming"}
_WHICH_TYPE = "Movies or shows?"


def _ask(question: str, choices: Sequence[Choice]) -> Act:
    async def act(reply: Reply) -> None:
        await reply.say(question, view=ActView(*(ActButton(*choice) for choice in choices)))

    return act


def _menu_choices(actions: "Actions") -> list[Choice]:
    jobs, library, watchlist = actions.jobs, actions.library, actions.watchlist
    types: list[tuple[str, MediaType | None]] = [
        ("Movies", MediaType.MOVIE),
        ("Shows", MediaType.SHOW),
        ("Both", None),
    ]
    of_a_type = {
        "library": [(label, partial(library.show_all, media_type=kind)) for label, kind in types],
        "watchlist": [
            (label, partial(watchlist.show_all, media_type=kind)) for label, kind in types
        ],
    }
    return [
        ("Popular", actions.discover.ask_type),
        ("Release dates", watchlist.upcoming),
        (COMING_UP, _ask(_WHICH_TYPE, of_a_type["watchlist"])),
        ("Library", _ask(_WHICH_TYPE, of_a_type["library"])),
        ("Downloads", actions.status.transfers),
        (
            "Jobs",
            _ask(
                "Which jobs?",
                [
                    ("Latest", jobs.show_all),
                    ("Downloading", lambda reply: jobs.show_all(reply, "DOWNLOADING")),
                    ("Need attention", actions.attention.start),
                    ("Failed", lambda reply: jobs.show_all(reply, "FAILED")),
                    ("Done", lambda reply: jobs.show_all(reply, "DONE")),
                ],
            ),
        ),
        ("Needs attention", actions.attention.start),
        ("Storage", actions.status.storage),
        ("Stop seeding", actions.status.stop_seeding),
        (
            "Delete",
            _ask(f"Pick what to delete from the library. {_WHICH_TYPE}", of_a_type["library"]),
        ),
        ("Messages on/off", actions.status.ask_messages),
        ("Website", actions.status.website),
        ("Clear chat", actions.chat.ask_clear),
    ]


class MenuView(PrivateView):
    """Works for good: its buttons have fixed ids, which the one registered at
    startup, without a timeout, answers. A sent one is forgotten after a while."""

    def __init__(self, actions: "Actions", *, timeout: float | None = VIEW_TIMEOUT_SECONDS) -> None:
        super().__init__(timeout=timeout)
        for position, (label, act) in enumerate(_menu_choices(actions)):
            self.add_item(
                ActButton(
                    label,
                    act,
                    custom_id=f"{_ID_PREFIX}{_IDS_OF_RENAMED.get(label, label.casefold())}",
                    row=position // _BUTTONS_PER_ROW,
                )
            )


class AttentionView(PrivateView):
    """Under a message about something that needs an admin. Like the menu, it works
    for good."""

    def __init__(self, actions: "Actions", *, timeout: float | None = VIEW_TIMEOUT_SECONDS) -> None:
        super().__init__(timeout=timeout)
        self.add_item(
            ActButton(
                "Show me",
                actions.attention.start,
                custom_id="attention:show",
                style=discord.ButtonStyle.primary,
            )
        )


class OpenMenuButton(ActButton):
    def __init__(self, actions: "Actions") -> None:
        async def open_menu(reply: Reply) -> None:
            await reply.say(MENU_TEXT, view=MenuView(actions))

        super().__init__(OPEN_MENU_LABEL, open_menu, custom_id=_OPEN_MENU_ID)


class OpenMenuView(PrivateView):
    def __init__(self, actions: "Actions") -> None:
        super().__init__(timeout=None)
        self.add_item(OpenMenuButton(actions))
