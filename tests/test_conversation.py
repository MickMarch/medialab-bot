"""Messages: a title or the menu for approved people, a rude line for all others."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from medialab_bot.actions import Actions
from medialab_bot.brush_off import LINES
from medialab_bot.conversation import (
    MAX_TITLE_LENGTH,
    MENU_WORDS,
    TOO_LONG_MESSAGE,
    Conversation,
)
from medialab_bot.views.menu import MENU_TEXT, MenuView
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
def actions(mock_client, mock_config) -> Actions:
    actions = Actions(mock_client, mock_config)
    actions.search = MagicMock(search=AsyncMock())
    return actions


@pytest.fixture
def conversation(door, actions) -> Conversation:
    return Conversation(door, actions)


@pytest.mark.parametrize("text", ["dune", "Up", "F1", "It", "the  menu"])
async def test_a_title_is_searched(conversation, actions, text) -> None:
    message = _message(text)
    await conversation.handle(message, BOT)
    actions.search.search.assert_awaited_once_with(message.channel, " ".join(text.split()))
    message.reply.assert_not_awaited()


@pytest.mark.parametrize("text", [*sorted(MENU_WORDS), "MENU ", "", "/search dune"])
async def test_the_menu_opens(conversation, actions, text) -> None:
    message = _message(text)
    await conversation.handle(message, BOT)
    assert message.channel.send.await_args.args == (MENU_TEXT,)
    assert isinstance(message.channel.send.await_args.kwargs["view"], MenuView)
    actions.search.search.assert_not_awaited()


async def test_a_wall_of_text_is_not_searched(conversation, actions) -> None:
    message = _message("x" * (MAX_TITLE_LENGTH + 1))
    await conversation.handle(message, BOT)
    message.channel.send.assert_awaited_once_with(TOO_LONG_MESSAGE)
    actions.search.search.assert_not_awaited()


@pytest.mark.parametrize("text", ["dune", "menu", "/delete", ""])
async def test_a_stranger_only_gets_a_rude_line(
    conversation, door, actions, mock_client, text
) -> None:
    door.is_approved.return_value = False
    message = _message(text)
    await conversation.handle(message, BOT)
    message.reply.assert_awaited_once_with(LINES[0], mention_author=False)
    message.channel.send.assert_not_awaited()
    actions.search.search.assert_not_awaited()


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
