"""Who gets in: the gateway decides, the last list helps when it is away."""

import asyncio
import importlib
import pkgutil
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from medialab_contracts import BotPeopleResponse, BotPerson, BotPersonState

import medialab_bot
from medialab_bot.brush_off import LINES, BrushOff
from medialab_bot.door import Door
from medialab_bot.views.base import PrivateView
from tests.helpers import make_interaction

MICK = 100000000000000001
LONG_NAME = "x" * 500


def _user(user_id: int = MICK) -> SimpleNamespace:
    return SimpleNamespace(id=user_id, name="mick", display_name="Mick")


def _person(state: BotPersonState, user_id: int = MICK) -> BotPerson:
    return BotPerson(
        discord_user_id=str(user_id), username="mick", display_name="Mick", state=state
    )


@pytest.fixture
def client() -> MagicMock:
    client = MagicMock()
    client.note_bot_person = AsyncMock(return_value=_person(BotPersonState.APPROVED))
    client.get_bot_people = AsyncMock(return_value=None)
    return client


@pytest.fixture
def door(client) -> Door:
    return Door(client, BrushOff(clock=lambda: 0.0))


def _press(guild_id: int | None = None) -> MagicMock:
    interaction = make_interaction()
    interaction.user = _user()
    interaction.guild_id = guild_id
    return interaction


async def test_the_gateway_decides_and_learns_the_names(door, client) -> None:
    assert await door.is_approved(_user())
    user_id, names = client.note_bot_person.await_args.args
    assert (user_id, names.username, names.display_name) == (MICK, "mick", "Mick")


async def test_an_absurdly_long_name_is_cut(door) -> None:
    assert await door.is_approved(SimpleNamespace(id=MICK, name="mick", display_name=LONG_NAME))


async def test_removal_takes_effect_at_the_next_press(door, client) -> None:
    assert await door.is_approved(_user())
    client.note_bot_person.return_value = _person(BotPersonState.WAITING)
    interaction = _press()
    assert not await door.admits(interaction)
    assert interaction.response.send_message.await_args.args[0] in LINES
    client.note_bot_person.return_value = None
    assert not await door.is_approved(_user())


async def test_without_the_gateway_the_last_list_counts(door, client) -> None:
    client.note_bot_person.return_value = None
    assert not await door.is_approved(_user()), "no list was ever read"
    client.get_bot_people.return_value = BotPeopleResponse(
        people=[_person(BotPersonState.APPROVED), _person(BotPersonState.WAITING, MICK + 1)]
    )
    await door.refresh()
    client.get_bot_people.return_value = None
    await door.refresh()
    assert await door.is_approved(_user())
    assert not await door.is_approved(_user(MICK + 1))


async def test_a_flood_from_a_stranger_does_not_reach_the_gateway(door, client) -> None:
    client.note_bot_person.return_value = _person(BotPersonState.WAITING)
    for _ in range(5):
        if not await door.is_approved(_user()):
            door.brush_off(_user())
    client.note_bot_person.assert_awaited_once()


async def test_messages_that_arrive_together_ask_once(door, client) -> None:
    async def answer(*_) -> BotPerson:
        await asyncio.sleep(0.01)
        return _person(BotPersonState.APPROVED)

    client.note_bot_person.side_effect = answer
    assert all(await asyncio.gather(*(door.is_approved(_user()) for _ in range(30))))
    client.note_bot_person.assert_awaited_once()
    assert await door.is_approved(_user())
    assert client.note_bot_person.await_count == 2


async def test_a_second_press_by_a_stranger_is_answered_silently(door, client) -> None:
    client.note_bot_person.return_value = _person(BotPersonState.WAITING)
    await door.admits(_press())
    again = _press()
    assert not await door.admits(again)
    again.response.defer.assert_awaited_once()
    again.response.send_message.assert_not_awaited()


async def test_nobody_gets_in_from_inside_a_server(door, client) -> None:
    assert not await door.admits(_press(guild_id=5))
    client.note_bot_person.assert_not_awaited()


async def test_every_view_asks_the_door() -> None:
    for module in pkgutil.walk_packages(medialab_bot.__path__, "medialab_bot."):
        found = vars(importlib.import_module(module.name)).values()
        views = [v for v in found if isinstance(v, type) and issubclass(v, discord.ui.View)]
        for view in views:
            assert issubclass(view, PrivateView), view
            assert view.interaction_check is PrivateView.interaction_check, view


@pytest.mark.parametrize("answer", [True, False])
async def test_a_view_passes_the_doors_answer_on(answer) -> None:
    interaction = make_interaction()
    interaction.client.door.admits = AsyncMock(return_value=answer)
    assert await PrivateView().interaction_check(interaction) is answer
