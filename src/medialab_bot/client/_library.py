from medialab_contracts import (
    API_PREFIX,
    LibraryDeleteRequest,
    LibraryDeleteResult,
    LibraryDeletionPlan,
    LibraryFilesResponse,
    LibrarySelection,
    LibraryTitlesResponse,
)

from medialab_bot.client._base import _BaseClient
from medialab_bot.schemas.errors import GatewayError

_LIBRARY_PATH = f"{API_PREFIX}/library"


class _LibraryMixin(_BaseClient):
    async def list_library(self) -> LibraryTitlesResponse | None:
        return self._parse(LibraryTitlesResponse, await self._get(_LIBRARY_PATH))

    async def library_files(self, item_id: str) -> LibraryFilesResponse | None:
        data = await self._get(f"{_LIBRARY_PATH}/{item_id}/files")
        return self._parse(LibraryFilesResponse, data)

    async def library_deletion_plan(
        self, selection: LibrarySelection
    ) -> LibraryDeletionPlan | None:
        data = await self._post(f"{_LIBRARY_PATH}/deletion-plan", selection.model_dump(mode="json"))
        return self._parse(LibraryDeletionPlan, data)

    async def delete_from_library(
        self, request: LibraryDeleteRequest
    ) -> LibraryDeleteResult | GatewayError | None:
        data = await self._post_or_error(
            f"{_LIBRARY_PATH}/delete",
            request.model_dump(mode="json"),
            timeout=self._torrent_search_timeout,
        )
        if isinstance(data, GatewayError):
            return data
        return self._parse(LibraryDeleteResult, data)
