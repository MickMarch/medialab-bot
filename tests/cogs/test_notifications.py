from unittest.mock import AsyncMock, MagicMock

import aiohttp
import discord
import pytest
from medialab_contracts import NoticeOutcome, PendingNotice, PendingNoticesResponse

from medialab_bot.cogs.notifications import (
    BLOCKED_MESSAGE,
    GATEWAY_FAILED_MESSAGE,
    OFF_MESSAGE,
    ON_MESSAGE,
    UNREACHABLE_MESSAGE,
    NotificationsCog,
)
from tests.helpers import make_interaction

pytestmark = pytest.mark.asyncio

USER_ID = 100000000000000001
CANNOT_MESSAGE_USER = 50007
UNKNOWN_USER = 10013


def _http_error(
    kind: type[discord.HTTPException], status: int, code: int = 0
) -> discord.HTTPException:
    return kind(MagicMock(status=status, reason=""), {"code": code, "message": "no"})


BLOCKED = _http_error(discord.Forbidden, 403, CANNOT_MESSAGE_USER)


def _notice(number: int, recipient: int = USER_ID) -> PendingNotice:
    return PendingNotice(
        id=number, recipient_id=str(recipient), content=f"message {number}", nonce=f"n{number}"
    )


@pytest.fixture
def user() -> MagicMock:
    user = MagicMock()
    user.send = AsyncMock(return_value=MagicMock(id=77))
    return user


@pytest.fixture
def bot(user) -> MagicMock:
    bot = MagicMock()
    bot.get_user.return_value = None
    bot.fetch_user = AsyncMock(return_value=user)
    return bot


@pytest.fixture
def cog(bot, mock_client) -> NotificationsCog:
    mock_client.get_pending_notices = AsyncMock(return_value=PendingNoticesResponse(notices=[]))
    mock_client.report_notice_results = AsyncMock(return_value=True)
    mock_client.turn_notices_on = AsyncMock(return_value=True)
    mock_client.turn_notices_off = AsyncMock(return_value=True)
    return NotificationsCog(bot, mock_client, poll_seconds=30)


def _waiting(mock_client, *notices: PendingNotice) -> None:
    mock_client.get_pending_notices.return_value = PendingNoticesResponse(notices=list(notices))


def _reported(mock_client) -> list[tuple[int, NoticeOutcome]]:
    results = mock_client.report_notice_results.await_args.args[0]
    return [(result.id, result.outcome) for result in results]


async def test_sends_then_reports_with_discords_id(cog, mock_client, user):
    _waiting(mock_client, _notice(1))
    await cog.deliver_waiting()
    assert user.send.await_args.args == ("message 1",)
    assert user.send.await_args.kwargs["nonce"] == "n1"
    result = mock_client.report_notice_results.await_args.args[0][0]
    assert (result.outcome, result.message_id) == (NoticeOutcome.SENT, "77")


async def test_nothing_waiting_reports_nothing(cog, mock_client):
    await cog.deliver_waiting()
    mock_client.report_notice_results.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (BLOCKED, NoticeOutcome.FAILED),
        (_http_error(discord.NotFound, 404, UNKNOWN_USER), NoticeOutcome.FAILED),
        (_http_error(discord.HTTPException, 400), NoticeOutcome.FAILED),
        (_http_error(discord.Forbidden, 403), NoticeOutcome.RETRY),
        (_http_error(discord.HTTPException, 429), NoticeOutcome.RETRY),
        (_http_error(discord.DiscordServerError, 503), NoticeOutcome.RETRY),
        (aiohttp.ClientConnectionError(), NoticeOutcome.RETRY),
        (TimeoutError(), NoticeOutcome.RETRY),
        (RuntimeError("bug"), NoticeOutcome.RETRY),
    ],
)
async def test_only_a_clear_refusal_is_final(cog, mock_client, user, error, outcome):
    _waiting(mock_client, _notice(1))
    user.send.side_effect = error
    await cog.deliver_waiting()
    assert _reported(mock_client) == [(1, outcome)]
    assert mock_client.report_notice_results.await_args.args[0][0].error


async def test_one_blocked_person_does_not_stop_the_others(cog, mock_client, user):
    _waiting(mock_client, _notice(1), _notice(2, recipient=USER_ID + 1))
    user.send.side_effect = [BLOCKED, MagicMock(id=78)]
    await cog.deliver_waiting()
    assert _reported(mock_client) == [(1, NoticeOutcome.FAILED), (2, NoticeOutcome.SENT)]


async def test_a_report_the_gateway_missed_is_repeated_before_sending_more(cog, mock_client, user):
    _waiting(mock_client, _notice(1))
    mock_client.report_notice_results.return_value = False
    await cog.deliver_waiting()
    await cog.deliver_waiting()
    assert user.send.await_count == 1, "accepted by Discord, so not sent again"
    _waiting(mock_client)
    mock_client.report_notice_results.return_value = True
    await cog.deliver_waiting()
    assert _reported(mock_client) == [(1, NoticeOutcome.SENT)]
    mock_client.report_notice_results.reset_mock()
    await cog.deliver_waiting()
    mock_client.report_notice_results.assert_not_awaited()


async def test_a_report_that_is_never_accepted_does_not_hold_up_new_messages(
    cog, mock_client, user
):
    mock_client.report_notice_results.return_value = False
    _waiting(mock_client, _notice(1))
    await cog.deliver_waiting()
    _waiting(mock_client, _notice(1), _notice(2))
    await cog.deliver_waiting()
    assert [call.args[0] for call in user.send.await_args_list] == ["message 1", "message 2"]
    assert _reported(mock_client) == [(1, NoticeOutcome.SENT), (2, NoticeOutcome.SENT)]


async def test_gateway_down_sends_nothing(cog, mock_client, user):
    mock_client.get_pending_notices.return_value = None
    await cog.deliver_waiting()
    user.send.assert_not_awaited()


async def test_the_loop_survives_an_unexpected_error(cog, mock_client):
    mock_client.get_pending_notices.side_effect = RuntimeError("bug")
    await cog._poll.coro(cog)


async def _run(cog, command) -> str:
    interaction = make_interaction()
    interaction.user.id = USER_ID
    await command.callback(cog, interaction)
    assert interaction.followup.send.await_args.kwargs["ephemeral"] is True
    return interaction.followup.send.await_args.args[0]


async def test_on_checks_that_messages_arrive(cog, mock_client, user):
    assert await _run(cog, cog.on) == ON_MESSAGE
    user.send.assert_awaited_once()
    mock_client.turn_notices_on.assert_awaited_once_with(USER_ID)


@pytest.mark.parametrize(
    ("error", "reply"), [(BLOCKED, BLOCKED_MESSAGE), (TimeoutError(), UNREACHABLE_MESSAGE)]
)
async def test_on_turns_nothing_on_when_messages_do_not_arrive(
    cog, mock_client, user, error, reply
):
    user.send.side_effect = error
    assert await _run(cog, cog.on) == reply
    mock_client.turn_notices_on.assert_not_awaited()


async def test_off(cog, mock_client):
    assert await _run(cog, cog.off) == OFF_MESSAGE
    mock_client.turn_notices_off.assert_awaited_once_with(USER_ID)


async def test_gateway_failure_is_said(cog, mock_client):
    mock_client.turn_notices_on.return_value = False
    mock_client.turn_notices_off.return_value = False
    assert await _run(cog, cog.on) == GATEWAY_FAILED_MESSAGE
    assert await _run(cog, cog.off) == GATEWAY_FAILED_MESSAGE
