from medialab_contracts import (
    API_PREFIX,
    FollowRequest,
    MediaType,
    MovieFollowRequest,
    MovieReleaseState,
    SeasonFollowMode,
    SeasonFollowState,
    UpcomingResponse,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistResponse,
)

from medialab_bot.client._base import _BaseClient
from medialab_bot.schemas.watchlist import FollowCheckResponse, FollowedShow

_WATCHLIST_PATH = f"{API_PREFIX}/watchlist"
# The gateway searches and submits before it answers.
_CHECK_TIMEOUT_SECONDS = 120.0
# A card does not wait longer for a movie's dates; it then shows every button.
_RELEASE_TIMEOUT_SECONDS = 4.0


def _path(media_type: MediaType, tmdb_id: int) -> str:
    return f"{_WATCHLIST_PATH}/{media_type.value}/{tmdb_id}"


class _WatchlistMixin(_BaseClient):
    async def list_watchlist(self, media_type: MediaType | None = None) -> WatchlistResponse | None:
        params = {} if media_type is None else {"media_type": media_type.value}
        data = await self._get(_WATCHLIST_PATH, params=params)
        return self._parse(WatchlistResponse, data)

    async def upcoming(self) -> UpcomingResponse | None:
        """The release dates ahead of everything followed."""
        return self._parse(UpcomingResponse, await self._get(f"{_WATCHLIST_PATH}/upcoming"))

    async def movie_release(self, tmdb_id: int) -> MovieReleaseState | None:
        """Whether a movie is in cinemas or out at home now."""
        data = await self._get(
            f"{_path(MediaType.MOVIE, tmdb_id)}/release", timeout=_RELEASE_TIMEOUT_SECONDS
        )
        return self._parse(MovieReleaseState, data)

    async def add_to_watchlist(
        self, media_type: MediaType, tmdb_id: int, request: WatchlistAddRequest
    ) -> WatchlistItem | None:
        data = await self._put(_path(media_type, tmdb_id), json=request.model_dump(mode="json"))
        return self._parse(WatchlistItem, data)

    async def remove_from_watchlist(self, media_type: MediaType, tmdb_id: int) -> bool:
        return await self._delete_no_content(_path(media_type, tmdb_id))

    async def follow(
        self, media_type: MediaType, tmdb_id: int, request: FollowRequest | MovieFollowRequest
    ) -> WatchlistItem | None:
        """The title must already be on the watchlist; the gateway answers 404 otherwise.
        What was not chosen is left out, so the gateway takes it from the settings."""
        data = await self._put(
            f"{_path(media_type, tmdb_id)}/follow",
            json=request.model_dump(mode="json", exclude_unset=True),
        )
        return self._parse(WatchlistItem, data)

    async def pause_follow(self, media_type: MediaType, tmdb_id: int) -> WatchlistItem | None:
        data = await self._post(f"{_path(media_type, tmdb_id)}/follow/pause")
        return self._parse(WatchlistItem, data)

    async def resume_follow(self, media_type: MediaType, tmdb_id: int) -> WatchlistItem | None:
        data = await self._post(f"{_path(media_type, tmdb_id)}/follow/resume")
        return self._parse(WatchlistItem, data)

    async def check_follow(self, media_type: MediaType, tmdb_id: int) -> FollowCheckResponse | None:
        data = await self._post(
            f"{_path(media_type, tmdb_id)}/follow/check", timeout=_CHECK_TIMEOUT_SECONDS
        )
        return self._parse(FollowCheckResponse, data)

    async def retry_movie(self, tmdb_id: int) -> WatchlistItem | None:
        data = await self._post(f"{_path(MediaType.MOVIE, tmdb_id)}/retry")
        return self._parse(WatchlistItem, data)

    async def watchlist_episodes(self, tmdb_id: int) -> FollowedShow | None:
        data = await self._get(f"{_path(MediaType.SHOW, tmdb_id)}/episodes")
        return self._parse(FollowedShow, data)

    async def decide_season(
        self, tmdb_id: int, season: int, mode: SeasonFollowMode
    ) -> SeasonFollowState | None:
        data = await self._post(
            f"{_path(MediaType.SHOW, tmdb_id)}/seasons/{season}/decision", json={"mode": mode.value}
        )
        return self._parse(SeasonFollowState, data)

    async def retry_episode(self, tmdb_id: int, season: int, episode: int) -> bool:
        return await self._delete_no_content(
            f"{_path(MediaType.SHOW, tmdb_id)}/episodes/{season}/{episode}/submission"
        )
