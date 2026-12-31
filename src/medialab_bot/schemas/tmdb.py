from typing import Any

from medialab_contracts import FollowLevel
from pydantic import BaseModel


class TmdbSearchResult(BaseModel):
    tmdb_id: int
    title: str
    year: str
    media_type: str
    overview: str
    vote_average: float
    poster_path: str | None
    on_watchlist: bool = False
    follow_level: FollowLevel | None = None
    in_library: bool = False
    country: str | None = None


class TmdbSearchResponse(BaseModel):
    status: str
    message: str
    data: list[TmdbSearchResult]


class TmdbMediaDetailResponse(BaseModel):
    status: str
    message: str
    data: dict[str, Any] | None
