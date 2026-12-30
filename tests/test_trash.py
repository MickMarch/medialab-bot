"""A trash can on a message of the bot deletes it."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from medialab_contracts import BotPeopleResponse, BotPerson, BotPersonState

from medialab_bot.bot import MedialabBot
from medialab_bot.memory import Talk
from medialab_bot.views.base import Reply

MICK, STRANGER, BOT = 1, 2, 9
CHANNEL, MESSAGE = 70, 80
WASTEBASKET = "\U0001f5d1"


@pytest.fixture
async def bot(mock_client, mock_config, mocker) -> MedialabBot:
    bot = MedialabBot(mock_client, mock_config)
    mocker.patch.object(bot._connection, "user", SimpleNamespace(id=BOT))
    mocker.patch.object(bot.http, "delete_message", AsyncMock())
    people = [(MICK, BotPersonState.APPROVED), (STRANGER, BotPersonState.WAITING)]
    mock_client.get_bot_people = AsyncMock(
        return_value=BotPeopleResponse(
            people=[
                BotPerson(discord_user_id=str(i), username="x", display_name="X", state=state)
                for i, state in people
            ]
        )
    )
    await bot.door.refresh()
    return bot


def _reaction(emoji: str = WASTEBASKET, **changes: Any) -> discord.RawReactionActionEvent:
    data = {
        "message_id": MESSAGE,
        "channel_id": CHANNEL,
        "user_id": MICK,
        "message_author_id": BOT,
        "type": 0,
        **changes,
    }
    return discord.RawReactionActionEvent(data, discord.PartialEmoji(name=emoji), "REACTION_ADD")


@pytest.mark.parametrize("emoji", [WASTEBASKET, WASTEBASKET + "\ufe0f"])
async def test_the_message_is_deleted(bot, emoji) -> None:
    await bot.on_raw_reaction_add(_reaction(emoji))
    bot.http.delete_message.assert_awaited_once()
    assert bot.http.delete_message.await_args.args == (CHANNEL, MESSAGE)


@pytest.mark.parametrize(
    "reaction",
    [
        _reaction("\U0001f44d"),
        _reaction(user_id=STRANGER),
        _reaction(user_id=3),
        _reaction(guild_id=5),
        _reaction(message_author_id=MICK),
    ],
    ids=["other emoji", "waiting", "unknown", "in a server", "own message"],
)
async def test_anything_else_does_nothing(bot, reaction) -> None:
    await bot.on_raw_reaction_add(reaction)
    bot.http.delete_message.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "logged"),
    [
        (discord.NotFound(MagicMock(status=404), "gone"), False),
        (discord.Forbidden(MagicMock(status=403), "no"), True),
    ],
)
async def test_a_refusal_is_logged_unless_it_is_gone(bot, caplog, error, logged) -> None:
    bot.http.delete_message.side_effect = error
    await bot.on_raw_reaction_add(_reaction())
    assert ("Could not delete" in caplog.text) is logged


async def test_reactions_in_private_messages_are_received(bot) -> None:
    assert bot.intents.dm_reactions


async def test_the_answer_arrives_when_its_note_was_deleted() -> None:
    note = MagicMock()
    note.edit = AsyncMock(side_effect=discord.NotFound(MagicMock(status=404), "gone"))
    send = AsyncMock(return_value=note)
    reply = Reply(send, Talk(), MICK, MagicMock())
    await reply.busy("Searching...")
    await reply.busy("Still searching...")
    await reply.say("Found it")
    assert [c.args or c.kwargs["content"] for c in send.await_args_list] == [
        ("Searching...",),
        ("Still searching...",),
        "Found it",
    ]
