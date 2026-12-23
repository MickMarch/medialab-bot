from medialab_contracts import (
    API_PREFIX,
    BestDownloadRequest,
    BestDownloadResult,
    ExistingCopy,
    MediaType,
)

from medialab_bot.client._base import _BaseClient
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.torrents import TorrentSearchResponse

_DOWNLOAD_ACCEPTED = 202
# The gateway searches, and searches again for a lower resolution.
_BEST_TIMEOUT_SECONDS = 180.0


class _TorrentsMixin(_BaseClient):
    async def search_torrents(
        self,
        query: str,
        media_type: MediaType,
        season: int | None = None,
        episode: int | None = None,
        alt_query: str | None = None,
    ) -> TorrentSearchResponse | None:
        params: dict[str, str | int] = {"query": query, "media_type": media_type.value}
        if alt_query:
            params["alt_query"] = alt_query
        if season is not None:
            params["season"] = season
        if episode is not None:
            params["episode"] = episode
        data = await self._get(
            f"{API_PREFIX}/search/torrents",
            params=params,
            timeout=self._torrent_search_timeout,
        )
        return self._parse(TorrentSearchResponse, data)

    async def download(
        self,
        source_url: str,
        media_type: MediaType,
        tmdb_id: int,
        release_name: str = "",
        *,
        season: int | None = None,
        episode: int | None = None,
        existing: ExistingCopy = ExistingCopy.ASK,
    ) -> DownloadResponse | GatewayError | None:
        # source_url is whatever the picked result carried - a magnet or an http
        # .torrent URL. The gateway resolves placement and fans out; it requires
        # media_type + tmdb_id (no title guessing). The scope the search ran with
        # is recorded on the job; a whole-series or movie job sends neither key.
        body = _download_body(source_url, media_type, tmdb_id, release_name, season, episode)
        body["existing"] = existing.value
        data = await self._post_or_error(
            f"{API_PREFIX}/download",
            json=body,
            expected_status=_DOWNLOAD_ACCEPTED,
        )
        if isinstance(data, GatewayError):
            return data
        return self._parse(DownloadResponse, data)

    async def download_best(
        self, request: BestDownloadRequest
    ) -> BestDownloadResult | GatewayError | None:
        """The gateway picks and starts it, or offers a lower resolution."""
        data = await self._post_or_error(
            f"{API_PREFIX}/download/best",
            json=request.model_dump(mode="json"),
            timeout=_BEST_TIMEOUT_SECONDS,
        )
        if isinstance(data, GatewayError):
            return data
        return self._parse(BestDownloadResult, data)

    async def redo(
        self,
        job_id: str,
        source_url: str,
        media_type: MediaType,
        tmdb_id: int,
        release_name: str,
        *,
        season: int | None = None,
        episode: int | None = None,
    ) -> DownloadResponse | GatewayError | None:
        """Deletes what the job downloaded and starts the replacement, as one action."""
        data = await self._post_or_error(
            f"{API_PREFIX}/jobs/{job_id}/redo",
            json=_download_body(source_url, media_type, tmdb_id, release_name, season, episode),
            expected_status=_DOWNLOAD_ACCEPTED,
        )
        if isinstance(data, GatewayError):
            return data
        return self._parse(DownloadResponse, data)


def _download_body(
    source_url: str,
    media_type: MediaType,
    tmdb_id: int,
    release_name: str,
    season: int | None,
    episode: int | None,
) -> dict[str, str | int]:
    body: dict[str, str | int] = {
        "source_url": source_url,
        "media_type": media_type.value,
        "tmdb_id": tmdb_id,
        "release_name": release_name,
    }
    if season is not None:
        body["season"] = season
    if episode is not None:
        body["episode"] = episode
    return body
