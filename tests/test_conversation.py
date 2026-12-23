"""Messages: an answer for approved people, a rude line for all others."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from medialab_bot.actions import Actions
from medialab_bot.brush_off import LINES
from medialab_bot.conversation import (
    MAX_LENGTH,
    TOO_LONG_MESSAGE,
    Conversation,
)
from medialab_bot.memory import Memory
from medialab_bot.tally import Tally
from medialab_bot.views.menu import MENU_TEXT
from tests.helpers import make_channel

BOT = MagicMock(spec=discord.ClientUser)
OWN_ROLE = object()


def _message(
    text: str = "dune", *, in_server: bool = False, mentions: tuple = (), roles: tuple = ()
) -> MagicMock:
    message = MagicMock()
    message.type = discord.MessageType.default
    message.author.bot = False
    message.content = text
    message.guild = MagicMock(self_role=OWN_ROLE) if in_server else None
    message.mentions = list(mentions)
    message.role_mentions = list(roles)
    kind = discord.TextChannel if in_server else discord.DMChannel
    message.channel = make_channel(spec=kind)
    message.reply = AsyncMock()
    return message


@pytest.fixture
def door() -> MagicMock:
    door = MagicMock()
    door.is_approved = AsyncMock(return_value=True)
    door.brush_off.return_value = LINES[0]
    return door


@pytest.fixture
def conversation(door, mock_client, mock_config) -> Conversation:
    return Conversation(door, Actions(mock_client, mock_config), Memory(), Tally())


async def test_an_approved_person_gets_an_answer(conversation) -> None:
    message = _message("menu")
    await conversation.handle(message, BOT)
    assert message.channel.send.await_args.kwargs["content"] == MENU_TEXT
    message.reply.assert_not_awaited()


async def test_a_wall_of_text_is_not_searched(conversation, mock_client) -> None:
    message = _message("x" * (MAX_LENGTH + 1))
    await conversation.handle(message, BOT)
    message.channel.send.assert_awaited_once_with(content=TOO_LONG_MESSAGE)
    mock_client.search_tmdb.assert_not_awaited()


@pytest.mark.parametrize("text", ["dune", "menu", "/delete", ""])
async def test_a_stranger_only_gets_a_rude_line(conversation, door, mock_client, text) -> None:
    door.is_approved.return_value = False
    message = _message(text)
    await conversation.handle(message, BOT)
    message.reply.assert_awaited_once_with(LINES[0], mention_author=False)
    message.channel.send.assert_not_awaited()
    mock_client.search_tmdb.assert_not_awaited()


async def test_a_stranger_who_just_had_one_gets_nothing(conversation, door) -> None:
    door.is_approved.return_value = False
    door.brush_off.return_value = None
    message = _message()
    await conversation.handle(message, BOT)
    message.reply.assert_not_awaited()


@pytest.mark.parametrize("to_bot", [{"mentions": (BOT,)}, {"roles": (OWN_ROLE,)}])
async def test_in_a_server_everyone_gets_a_rude_line(conversation, door, to_bot) -> None:
    message = _message("menu", in_server=True, **to_bot)
    await conversation.handle(message, BOT)
    message.reply.assert_awaited_once_with(LINES[0], mention_author=False)
    message.channel.send.assert_not_awaited()
    door.is_approved.assert_not_awaited()


async def test_a_server_that_is_not_loaded_yet_is_still_a_server(conversation, door) -> None:
    message = _message("menu", in_server=True, mentions=(BOT,))
    message.guild = None
    await conversation.handle(message, BOT)
    message.reply.assert_awaited_once_with(LINES[0], mention_author=False)
    message.channel.send.assert_not_awaited()
    door.is_approved.assert_not_awaited()


async def test_other_talk_in_a_server_is_none_of_its_business(conversation, door) -> None:
    message = _message(in_server=True)
    await conversation.handle(message, BOT)
    message.reply.assert_not_awaited()
    door.brush_off.assert_not_called()


async def test_bots_and_system_messages_are_ignored(conversation, door) -> None:
    from_bot, pinned = _message(), _message()
    from_bot.author.bot = True
    pinned.type = discord.MessageType.pins_add
    for message in (from_bot, pinned):
        await conversation.handle(message, BOT)
        message.reply.assert_not_awaited()
    door.is_approved.assert_not_awaited()


async def test_a_reply_discord_refuses_is_not_an_error(conversation, door) -> None:
    door.is_approved.return_value = False
    message = _message()
    message.reply.side_effect = discord.Forbidden(MagicMock(status=403), "no")
    await conversation.handle(message, BOT)
