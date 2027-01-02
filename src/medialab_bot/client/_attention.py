import httpx
from medialab_contracts import (
    API_PREFIX,
    AcceptFoundRequest,
    AttentionAction,
    AttentionResponse,
    AttentionResult,
    GroupAnswerRequest,
    MediaType,
    OptionsSearchRequest,
)

from medialab_bot.client._base import _BaseClient
from medialab_bot.constants import BEST_DOWNLOAD_TIMEOUT_SECONDS
from medialab_bot.schemas.errors import GatewayError

_ATTENTION_PATH = f"{API_PREFIX}/attention"


def _search_path(media_type: MediaType, tmdb_id: int) -> str:
    return f"{API_PREFIX}/titles/{media_type.value}/{tmdb_id}/search"


class _AttentionMixin(_BaseClient):
    async def attention(self) -> AttentionResponse | None:
        """What needs the person who asks."""
        return self._parse(AttentionResponse, await self._get(_ATTENTION_PATH))

    async def deal_with(
        self, item_id: str, action: AttentionAction
    ) -> AttentionResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_ATTENTION_PATH}/{item_id}/{action.value}", timeout=BEST_DOWNLOAD_TIMEOUT_SECONDS
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def deal_with_several(
        self, media_type: MediaType, tmdb_id: int, item_ids: list[str], action: AttentionAction
    ) -> AttentionResult | GatewayError | None:
        data = await self._post_or_error(
            f"{API_PREFIX}/titles/{media_type.value}/{tmdb_id}/attention/{action.value}",
            json=GroupAnswerRequest(item_ids=item_ids).model_dump(mode="json"),
            expected_status=httpx.codes.ACCEPTED,
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def search_with_options(
        self, media_type: MediaType, tmdb_id: int, request: OptionsSearchRequest
    ) -> AttentionResult | GatewayError | None:
        """Looks for other copies; nothing starts yet."""
        data = await self._post_or_error(
            _search_path(media_type, tmdb_id),
            json=request.model_dump(mode="json"),
            expected_status=httpx.codes.ACCEPTED,
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def accept_found(
        self, media_type: MediaType, tmdb_id: int, search_id: str
    ) -> AttentionResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_search_path(media_type, tmdb_id)}/accept",
            json=AcceptFoundRequest(search_id=search_id).model_dump(),
            expected_status=httpx.codes.ACCEPTED,
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def forget_search(self, media_type: MediaType, tmdb_id: int) -> AttentionResult | None:
        data = await self._delete(_search_path(media_type, tmdb_id))
        return self._parse(AttentionResult, data)

    async def done_with(self, item_id: str) -> AttentionResult | GatewayError | None:
        """Tell the admins that a title in the library is not needed anymore."""
        data = await self._post_or_error(f"{API_PREFIX}/library/{item_id}/done-with")
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)
