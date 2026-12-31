import asyncio
import logging

from medialab_contracts import API_PREFIX, BotPeopleResponse, BotPerson, BotPersonSeenRequest

from medialab_bot.client._asking import for_the_bot
from medialab_bot.client._base import _BaseClient

logger = logging.getLogger(__name__)

_PEOPLE_PATH = f"{API_PREFIX}/bot/people"
# Discord gives up on a button press after three seconds, and this is asked first.
_ANSWER_WITHIN_SECONDS = 1.5


class _PeopleMixin(_BaseClient):
    async def get_bot_people(self) -> BotPeopleResponse | None:
        with for_the_bot():
            data = await self._get(_PEOPLE_PATH, timeout=_ANSWER_WITHIN_SECONDS)
        return self._parse(BotPeopleResponse, data)

    async def note_bot_person(self, user_id: int, names: BotPersonSeenRequest) -> BotPerson | None:
        try:
            # The HTTP client's own timeout counts connecting and reading apart.
            async with asyncio.timeout(_ANSWER_WITHIN_SECONDS):
                with for_the_bot():
                    data = await self._put(
                        f"{_PEOPLE_PATH}/{user_id}", json=names.model_dump(mode="json")
                    )
        except TimeoutError:
            logger.warning("The gateway took too long to say who may use the bot")
            return None
        return self._parse(BotPerson, data)
