import asyncio
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import discord
import pytest
from medialab_contracts import NoticeOutcome, PendingNotice, PendingNoticesResponse

from medialab_bot.cogs.notifications import NotificationsCog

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
def door() -> MagicMock:
    return MagicMock(refresh=AsyncMock())


@pytest.fixture
def menu() -> MagicMock:
    return MagicMock()


@pytest.fixture
def cog(bot, mock_client, door, menu) -> NotificationsCog:
    mock_client.get_pending_notices = AsyncMock(return_value=PendingNoticesResponse(notices=[]))
    mock_client.report_notice_results = AsyncMock(return_value=True)
    return NotificationsCog(
        bot, mock_client, door, lambda notice: menu if notice.show_menu else None, poll_seconds=30
    )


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


async def test_the_list_of_people_is_kept_fresh_on_every_round(cog, door):
    await cog._poll.coro(cog)
    door.refresh.assert_awaited_once()


async def test_a_hello_brings_the_menu(cog, mock_client, user, menu):
    _waiting(mock_client, _notice(1).model_copy(update={"show_menu": True}), _notice(2))
    await cog.deliver_waiting()
    first, second = user.send.await_args_list
    assert first.kwargs["view"] is menu
    assert "view" not in second.kwargs


@pytest.mark.parametrize("error", [None, _http_error(discord.NotFound, 404), OSError("away")])
async def test_a_message_takes_the_place_of_the_earlier_one(cog, mock_client, user, error):
    steps: list[str] = []
    sent = user.send.return_value
    earlier = MagicMock(delete=AsyncMock(side_effect=error or (lambda: steps.append("deleted"))))
    sent.channel.get_partial_message = MagicMock(return_value=earlier)
    user.send.side_effect = lambda *_, **__: steps.append("sent") or sent
    _waiting(mock_client, _notice(1).model_copy(update={"replaces": "55"}))
    await cog.deliver_waiting()
    sent.channel.get_partial_message.assert_called_once_with(55)
    assert steps == (["sent"] if error else ["sent", "deleted"])
    assert _reported(mock_client) == [(1, NoticeOutcome.SENT)]


async def test_a_deletion_that_hangs_does_not_hold_up_the_report(cog, mock_client, user, mocker):
    mocker.patch("medialab_bot.delivery._DELETE_SECONDS", 0.01)
    earlier = MagicMock(delete=AsyncMock(side_effect=asyncio.Event().wait))
    user.send.return_value.channel.get_partial_message = MagicMock(return_value=earlier)
    _waiting(mock_client, _notice(1).model_copy(update={"replaces": "55"}))
    await cog.deliver_waiting()
    assert _reported(mock_client) == [(1, NoticeOutcome.SENT)]


async def test_what_was_not_sent_leaves_the_earlier_one(cog, mock_client, user):
    user.send.side_effect = OSError("away")
    _waiting(mock_client, _notice(1).model_copy(update={"replaces": "55"}))
    await cog.deliver_waiting()
    user.send.return_value.channel.get_partial_message.assert_not_called()
