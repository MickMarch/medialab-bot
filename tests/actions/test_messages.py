from unittest.mock import AsyncMock

import pytest

from medialab_bot.actions.messages import (
    GATEWAY_FAILED_MESSAGE,
    OFF_MESSAGE,
    ON_MESSAGE,
    MessagesActions,
)
from tests.helpers import make_interaction

USER_ID = 100000000000000001


@pytest.mark.parametrize(
    ("press", "call", "text"),
    [("turn_on", "turn_notices_on", ON_MESSAGE), ("turn_off", "turn_notices_off", OFF_MESSAGE)],
)
@pytest.mark.parametrize("done", [True, False])
async def test_messages_on_and_off(mock_client, press, call, text, done) -> None:
    gateway = AsyncMock(return_value=done)
    setattr(mock_client, call, gateway)
    interaction = make_interaction()
    interaction.user.id = USER_ID
    await getattr(MessagesActions(mock_client), press)(interaction)
    gateway.assert_awaited_once_with(USER_ID)
    assert interaction.followup.send.await_args.args == (text if done else GATEWAY_FAILED_MESSAGE,)
