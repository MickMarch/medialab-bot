"""Private messages: send one, and say truthfully what became of it."""

import asyncio
import logging

import aiohttp
import discord
from medialab_contracts import NoticeOutcome, NoticeResult, PendingNotice

logger = logging.getLogger(__name__)

_UNKNOWN_USER = 10013
_CANNOT_MESSAGE_USER = 50007
_NO_SHARED_SERVER = 50278
_REFUSED_FOR_GOOD = {
    _UNKNOWN_USER: "This Discord account no longer exists.",
    _CANNOT_MESSAGE_USER: "This person does not accept private messages from the bot.",
    _NO_SHARED_SERVER: "This person no longer shares a server with the bot.",
}
_BAD_REQUEST = 400


async def send_private(
    bot: discord.Client, user_id: int, content: str, *, nonce: str
) -> discord.Message:
    user = bot.get_user(user_id) or await bot.fetch_user(user_id)
    return await user.send(
        content,
        nonce=nonce,
        allowed_mentions=discord.AllowedMentions.none(),
        suppress_embeds=True,
    )


def refusal(error: Exception) -> str | None:
    """Why Discord will never take this message, or None when it may yet."""
    if not isinstance(error, discord.HTTPException):
        return None
    if error.code in _REFUSED_FOR_GOOD:
        return _REFUSED_FOR_GOOD[error.code]
    if error.status == _BAD_REQUEST:
        return f"Discord refused the message: {error.text or error.code}"
    return None


async def deliver(bot: discord.Client, notice: PendingNotice) -> NoticeResult:
    """Send one message. Anything short of a clear refusal is tried again, so
    a disconnect, rate limit or outage never loses it."""
    try:
        message = await send_private(
            bot, int(notice.recipient_id), notice.content, nonce=notice.nonce
        )
    except Exception as error:
        refused = refusal(error)
        if refused is not None:
            logger.warning("Message %d refused: %s", notice.id, refused)
            return NoticeResult(id=notice.id, outcome=NoticeOutcome.FAILED, error=refused)
        reason = _transient_reason(error)
        logger.warning("Message %d not sent, will try again: %s", notice.id, reason)
        return NoticeResult(id=notice.id, outcome=NoticeOutcome.RETRY, error=reason)
    return NoticeResult(id=notice.id, outcome=NoticeOutcome.SENT, message_id=str(message.id))


def _transient_reason(error: Exception) -> str:
    if isinstance(error, (aiohttp.ClientError, asyncio.TimeoutError, OSError)):
        return "Discord could not be reached."
    if isinstance(error, discord.HTTPException):
        return f"Discord answered with an error ({error.status}, code {error.code})."
    return f"Unexpected problem: {type(error).__name__}."
