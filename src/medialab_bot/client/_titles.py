from medialab_contracts import (
    API_PREFIX,
    CreditKind,
    CreditSort,
    MediaType,
    PeopleSearchResponse,
    PersonCreditsPage,
    ShowBrowseResponse,
    TitleDetail,
    VideosResponse,
)

from medialab_bot.client._base import _BaseClient

_CREDITS_SHOWN = 50


class _TitlesMixin(_BaseClient):
    """A title's cast, trailers and episodes, and what a person was in."""

    async def title_detail(self, media_type: MediaType, tmdb_id: int) -> TitleDetail | None:
        data = await self._get(f"{API_PREFIX}/titles/{media_type.value}/{tmdb_id}")
        return self._parse(TitleDetail, data)

    async def videos(
        self, media_type: MediaType, tmdb_id: int, season: int | None = None
    ) -> VideosResponse | None:
        params = {} if season is None else {"season": season}
        data = await self._get(
            f"{API_PREFIX}/search/tmdb/{media_type.value}/{tmdb_id}/videos", params=params
        )
        return self._parse(VideosResponse, data)

    async def browse_show(self, tmdb_id: int) -> ShowBrowseResponse | None:
        data = await self._get(f"{API_PREFIX}/shows/{tmdb_id}")
        return self._parse(ShowBrowseResponse, data)

    async def search_people(self, query: str) -> PeopleSearchResponse | None:
        data = await self._get(f"{API_PREFIX}/search/people", params={"query": query})
        return self._parse(PeopleSearchResponse, data)

    async def person_credits(
        self, person_id: int, kind: CreditKind = CreditKind.ALL
    ) -> PersonCreditsPage | None:
        params = {
            "page_size": _CREDITS_SHOWN,
            "sort": CreditSort.POPULAR.value,
            "kind": kind.value,
        }
        data = await self._get(f"{API_PREFIX}/people/{person_id}", params=params)
        return self._parse(PersonCreditsPage, data)
