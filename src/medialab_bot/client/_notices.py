from medialab_contracts import (
    API_PREFIX,
    NoticeResult,
    NoticeResultsRequest,
    PendingNoticesResponse,
)

from medialab_bot.client._base import _BaseClient

_NOTICES_PATH = f"{API_PREFIX}/notices"


class _NoticesMixin(_BaseClient):
    async def get_pending_notices(self) -> PendingNoticesResponse | None:
        data = await self._get(f"{_NOTICES_PATH}/pending")
        return self._parse(PendingNoticesResponse, data)

    async def report_notice_results(self, results: list[NoticeResult]) -> bool:
        body = NoticeResultsRequest(results=results)
        return await self._post_no_content(
            f"{_NOTICES_PATH}/results", json=body.model_dump(mode="json")
        )

    async def turn_notices_on(self, discord_user_id: int) -> bool:
        return await self._put_no_content(f"{_NOTICES_PATH}/recipients/{discord_user_id}")

    async def turn_notices_off(self, discord_user_id: int) -> bool:
        return await self._delete_no_content(f"{_NOTICES_PATH}/recipients/{discord_user_id}")
