"""Clearing the private chat: only the bot's messages, only after a press."""

import asyncio
from unittest.mock import MagicMock

import discord
import pytest

from medialab_bot.actions.chat import (
    ALREADY_CLEARING_MESSAGE,
    CLEARING_MESSAGE,
    DONE_MESSAGE,
    NOT_READ_MESSAGE,
    NOTHING_TO_CLEAR_MESSAGE,
    STOPPED_MESSAGE,
)
from tests.chat.person import Shown


def _of_the_bot(mick) -> list[str]:
    return [m.content for m in mick.chat.messages if m.author.bot]


def _of_mick(mick) -> list[str]:
    return [m.content for m in mick.chat.messages if not m.author.bot]


async def test_it_asks_first_and_counts_only_its_own(mick) -> None:
    await mick.write("storage")
    await mick.write("help")
    question = await mick.write("clear chat")
    assert "Delete my 2 messages here?" in question.content
    assert "What you wrote stays" in question.content
    assert question.buttons[0] == "Delete 2 messages"
    assert len(_of_the_bot(mick)) == 3


async def test_a_press_deletes_them_all_and_the_note_goes_away(mick) -> None:
    await mick.write("storage")
    await mick.write("clear messages")
    note = await mick.press("Delete 1 message")
    # The question goes too.
    assert _of_the_bot(mick) == [note.content]
    assert note.content == DONE_MESSAGE
    assert note.gone_after
    assert _of_mick(mick) == ["storage", "clear messages"]


async def test_nothing_to_delete(mick) -> None:
    assert (await mick.write("clear chat")).content == NOTHING_TO_CLEAR_MESSAGE


async def test_the_last_list_is_forgotten(mick) -> None:
    await mick.write("find dune")
    assert mick.memory.of(mick.user_id).title or mick.memory.of(mick.user_id).options
    await mick.write("clear chat")
    await mick.press("Delete 1 message")
    talk = mick.memory.of(mick.user_id)
    assert talk.title is None and not talk.options


async def test_what_arrives_while_clearing_stays(mick) -> None:
    await mick.write("storage")
    await mick.write("clear chat")
    delete = mick.chat.delete

    async def slowly(message) -> None:
        if mick.shown[-1].content == CLEARING_MESSAGE:
            await mick._send("Dune available")
        await delete(message)

    mick.chat.delete = slowly
    await mick.press("Delete 1 message")
    assert "Dune available" in _of_the_bot(mick)


async def test_a_message_already_gone_does_not_stop_it(mick) -> None:
    await mick.write("storage")
    await mick.write("help")
    await mick.write("clear chat")
    delete = mick.chat.delete
    gone = mick.shown[1]

    async def one_is_gone(message) -> None:
        if message is gone:
            raise discord.NotFound(MagicMock(status=404), "gone")
        await delete(message)

    mick.chat.delete = one_is_gone
    await mick.press("Delete 2 messages")
    assert mick.shown[0] not in mick.chat.messages


async def test_discord_stopping_it_is_said_and_stays(mick) -> None:
    for _ in range(3):
        await mick.write("storage")
    await mick.write("clear chat")
    mick.chat.refuses_after = 2
    note = await mick.press("Delete 3 messages")
    assert note.content == STOPPED_MESSAGE
    assert note.gone_after is None


async def _clear_with(mick, error: Exception, *, only: int | None = None):
    """Four answers, a question and a press, with ``error`` for one message or all."""
    for _ in range(4):
        await mick.write("storage")
    await mick.write("clear chat")
    delete, bad = mick.chat.delete, mick.shown[only] if only is not None else None

    async def fails(message) -> None:
        if bad is None or message is bad:
            raise error
        await delete(message)

    mick.chat.delete = fails
    return await mick.press("Delete 4 messages")


async def test_a_lost_connection_is_said(mick) -> None:
    note = await _clear_with(mick, ConnectionError())
    assert note.content == STOPPED_MESSAGE


async def test_one_that_cannot_be_deleted_does_not_keep_the_older_ones(mick) -> None:
    note = await _clear_with(mick, discord.Forbidden(MagicMock(status=403), "no"), only=2)
    assert "except for 1 message" in note.content
    assert mick.chat.messages.count(mick.shown[2]) == 1
    assert len(_of_the_bot(mick)) == 2


@pytest.mark.parametrize("fails", [False, True])
async def test_a_note_that_was_deleted_meanwhile(mick, mocker, fails) -> None:
    """After a good end nothing is missing; a stop is said again."""
    edit = Shown.edit

    async def edit_unless_note(message, **parts) -> None:
        if message.content == CLEARING_MESSAGE:
            raise discord.NotFound(MagicMock(status=404), "gone")
        await edit(message, **parts)

    mocker.patch.object(Shown, "edit", edit_unless_note)
    await mick.write("storage")
    await mick.write("clear chat")
    if fails:
        mick.chat.refuses_after = 0
    last = await mick.press("Delete 1 message")
    assert last.content == (STOPPED_MESSAGE if fails else CLEARING_MESSAGE)


async def test_what_another_app_wrote_is_left_alone(mick) -> None:
    await mick.write("storage")
    mick.shown[0].author.id = 7
    assert (await mick.write("clear chat")).content == NOTHING_TO_CLEAR_MESSAGE


async def test_an_unreadable_chat_is_said(mick) -> None:
    async def history(**_):
        raise discord.HTTPException(MagicMock(status=503), "away")
        yield

    mick.chat.history = history
    assert (await mick.write("clear chat")).content == NOT_READ_MESSAGE


async def test_a_second_press_while_it_runs_starts_nothing(mick) -> None:
    await mick.write("storage")
    first = await mick.write("clear chat")
    second = await mick.write("clear chat")
    delete, let_go = mick.chat.delete, asyncio.Event()

    async def waits(message) -> None:
        await let_go.wait()
        await delete(message)

    mick.chat.delete = waits
    running = asyncio.create_task(mick.press("Delete 1 message", on=first))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    while not any(m.content == CLEARING_MESSAGE for m in mick.shown):
        await asyncio.sleep(0)
    await mick.press("Delete 2 messages", on=second)
    assert mick.shown[-1].content == ALREADY_CLEARING_MESSAGE
    let_go.set()
    await running


async def test_the_menu_has_it(mick) -> None:
    await mick.write("menu")
    assert "Delete my 1 message here?" in (await mick.press("Clear chat")).content
