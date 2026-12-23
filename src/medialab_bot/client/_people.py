from medialab_contracts import API_PREFIX, BotPeopleResponse, BotPerson, BotPersonSeenRequest

from medialab_bot.client._base import _BaseClient

_PEOPLE_PATH = f"{API_PREFIX}/bot/people"
# Discord gives up on a button press after three seconds, and this is asked first.
_ANSWER_WITHIN_SECONDS = 1.5


class _PeopleMixin(_BaseClient):
    async def get_bot_people(self) -> BotPeopleResponse | None:
        data = await self._get(_PEOPLE_PATH, timeout=_ANSWER_WITHIN_SECONDS)
        return self._parse(BotPeopleResponse, data)

    async def note_bot_person(self, user_id: int, names: BotPersonSeenRequest) -> BotPerson | None:
        data = await self._put(
            f"{_PEOPLE_PATH}/{user_id}",
            json=names.model_dump(mode="json"),
            timeout=_ANSWER_WITHIN_SECONDS,
        )
        return self._parse(BotPerson, data)
