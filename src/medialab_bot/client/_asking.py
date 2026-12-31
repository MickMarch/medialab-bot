"""Who a call to the gateway is for. The gateway decides what they may do."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

import httpx
from medialab_contracts import DISCORD_CALLER_PREFIX, PERSON_HEADER, AccessCode

from medialab_bot.format import as_text

_ADMIN_ONLY_TEXT = "Only an admin of medialab can do that."
_NOT_APPROVED_TEXT = "An admin has to let you in first."

# Every message and press is answered in a task of its own, so this is never
# somebody else. Without a person the gateway refuses what is not the bot's own.
_asking: ContextVar[int | None] = ContextVar("asking", default=None)


class RefusedError(Exception):
    """The person may not do this; ``str()`` of it is what they are told."""


def answer_for(discord_user_id: int) -> None:
    """From here on, every call of this task is for them."""
    _asking.set(discord_user_id)


@contextmanager
def for_the_bot() -> Iterator[None]:
    """For what the bot needs itself, also while it answers somebody."""
    before = _asking.set(None)
    try:
        yield
    finally:
        _asking.reset(before)


async def say_who(request: httpx.Request) -> None:
    if (user_id := _asking.get()) is not None:
        request.headers[PERSON_HEADER] = f"{DISCORD_CALLER_PREFIX}{user_id}"


async def stop_when_refused(response: httpx.Response) -> None:
    """Raises, so that no action takes a refusal for a gateway that is away."""
    if response.status_code not in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        return
    if _asking.get() is None:
        return
    await response.aread()
    try:
        body = response.json()
    except ValueError:
        return
    if not isinstance(body, dict):
        return
    match body.get("code"):
        case AccessCode.ADMIN_ONLY.value:
            raise RefusedError(_ADMIN_ONLY_TEXT)
        case AccessCode.NOT_YOURS.value:
            raise RefusedError(as_text(str(body.get("detail", _ADMIN_ONLY_TEXT))))
        case AccessCode.SIGNED_OUT.value:
            raise RefusedError(_NOT_APPROVED_TEXT)
