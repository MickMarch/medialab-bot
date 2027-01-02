from medialab_contracts import (
    API_PREFIX,
    AttentionAction,
    AttentionItem,
    AttentionResponse,
    AttentionResult,
    GroupAnswerRequest,
    MediaType,
)

from medialab_bot.client._base import _BaseClient
from medialab_bot.constants import BEST_DOWNLOAD_TIMEOUT_SECONDS
from medialab_bot.schemas.errors import GatewayError

_ATTENTION_PATH = f"{API_PREFIX}/attention"


class _AttentionMixin(_BaseClient):
    async def attention(self) -> list[AttentionItem] | None:
        """What needs the person who asks."""
        response = self._parse(AttentionResponse, await self._get(_ATTENTION_PATH))
        return None if response is None else response.items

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
        )
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)

    async def done_with(self, item_id: str) -> AttentionResult | GatewayError | None:
        """Tell the admins that a title in the library is not needed anymore."""
        data = await self._post_or_error(f"{API_PREFIX}/library/{item_id}/done-with")
        return data if isinstance(data, GatewayError) else self._parse(AttentionResult, data)
