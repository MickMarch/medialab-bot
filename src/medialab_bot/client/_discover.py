from medialab_contracts import API_PREFIX, DiscoverResponse, GenresResponse, MediaType

from medialab_bot.client._base import _BaseClient


class _DiscoverMixin(_BaseClient):
    async def discover(
        self, media_type: MediaType, genre: int | None = None, page: int | None = None
    ) -> DiscoverResponse | None:
        # None covers every failure, TMDB_UNAVAILABLE (503) included.
        params: dict[str, int] = {}
        if genre is not None:
            params["genre"] = genre
        if page is not None:
            params["page"] = page
        data = await self._get(f"{API_PREFIX}/discover/{media_type.value}", params=params)
        return self._parse(DiscoverResponse, data)

    async def discover_genres(self, media_type: MediaType) -> GenresResponse | None:
        data = await self._get(f"{API_PREFIX}/discover/{media_type.value}/genres")
        return self._parse(GenresResponse, data)
