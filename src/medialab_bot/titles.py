"""One shape for a title, wherever it came from: a search, a list, a job, the library."""

from dataclasses import dataclass, replace

from medialab_contracts import (
    DiscoverItem,
    FollowedTitle,
    FollowLevel,
    FollowStart,
    LibraryTitle,
    MediaType,
    PersonCredit,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistKind,
)

from medialab_bot.constants import IN_LIBRARY_MARKER
from medialab_bot.embeds import display_title, follow_marker
from medialab_bot.format import as_text
from medialab_bot.media import from_tmdb_media_type
from medialab_bot.phrases import Wanted
from medialab_bot.schemas.jobs import JobView
from medialab_bot.schemas.tmdb import TmdbSearchResult

_SEPARATOR = " - "


@dataclass(frozen=True)
class Title:
    media_type: MediaType
    tmdb_id: int | None
    """None for a library title Jellyfin has not matched."""
    title: str
    year: str | None = None
    overview: str = ""
    poster_path: str | None = None
    rating: float | None = None
    in_library: bool = False
    marker: str | None = None
    """Whether it is being added or only news about it is sent; None for neither."""
    season: int | None = None
    """What the person is after; None is the whole title."""
    episode: int | None = None
    resolution: str | None = None
    start: FollowStart | None = None
    """Where downloading automatically is to begin."""
    country: str | None = None
    """Only for a show that shares its name with another."""
    typed: str | None = None
    """What was written to find it, searched as well: release names can differ
    from the name TMDB has."""

    @property
    def is_show(self) -> bool:
        return self.media_type is MediaType.SHOW

    @property
    def is_followed(self) -> bool:
        return self.marker is not None

    @property
    def is_downloaded_automatically(self) -> bool:
        return self.marker == follow_marker(FollowLevel.DOWNLOAD)

    @property
    def name(self) -> str:
        """``The Bear (2022), season 2, episode 5``."""
        parts = [self.name_without_scope]
        if self.season is not None:
            parts.append(f"season {self.season}")
        if self.episode is not None:
            parts.append(f"episode {self.episode}")
        return ", ".join(parts)

    @property
    def name_without_scope(self) -> str:
        return display_title(self.title, self.year, self.country)

    def covers(self, season: int | None, episode: int | None) -> bool:
        """Whether this holds, or is part of, that season or episode. No season
        is the whole show."""
        return (self.season is None or season in (None, self.season)) and (
            self.episode is None or episode in (None, self.episode)
        )

    def part(self, season: int, episode: int | None = None) -> "Title":
        return replace(self, season=season, episode=episode)

    @property
    def details(self) -> str:
        parts = [self.media_type.value]
        if self.rating:
            parts.append(f"{self.rating:.1f}")
        if self.in_library:
            parts.append(IN_LIBRARY_MARKER)
        if self.marker is not None:
            parts.append(self.marker)
        return _SEPARATOR.join(parts)

    @property
    def list_line(self) -> str:
        return _SEPARATOR.join([as_text(self.name), self.details])

    def narrowed(self, wanted: Wanted) -> "Title":
        """This title with the season, episode, resolution and start that were
        written; what was not written stays."""
        season, episode = self.season, self.episode
        if self.is_show and wanted.season is not None:
            # "Episode 2", asked which season, "season 1": still episode 2.
            pending = episode if season is None else None
            season, episode = wanted.season, wanted.episode or pending
        elif self.is_show and wanted.episode is not None:
            episode = wanted.episode
        return replace(
            self,
            season=season,
            episode=episode,
            resolution=wanted.resolution or self.resolution,
            start=wanted.start if self.is_show else None,
        )

    def is_same_as(self, other: "Title") -> bool:
        if self.tmdb_id is None or other.tmdb_id is None:
            return (self.media_type, self.title, self.year) == (
                other.media_type,
                other.title,
                other.year,
            )
        return (self.media_type, self.tmdb_id) == (other.media_type, other.tmdb_id)

    def watchlist_request(self) -> WatchlistAddRequest:
        return WatchlistAddRequest(
            title=self.title, year=self.year, poster_path=self.poster_path, overview=self.overview
        )


def from_search(result: TmdbSearchResult, typed: str | None = None) -> Title | None:
    """None for a result that is neither a movie nor a show."""
    media_type = from_tmdb_media_type(result.media_type)
    if media_type is None:
        return None
    return Title(
        media_type=media_type,
        tmdb_id=result.tmdb_id,
        title=result.title,
        year=result.year or None,
        overview=result.overview,
        poster_path=result.poster_path,
        rating=result.vote_average,
        in_library=result.in_library,
        country=result.country,
        marker=follow_marker(result.follow_level) if result.on_watchlist else None,
        typed=typed,
    )


def from_listing(item: DiscoverItem | PersonCredit) -> Title:
    return Title(
        media_type=item.media_type,
        tmdb_id=item.tmdb_id,
        title=item.title,
        year=item.year,
        overview=item.overview,
        poster_path=item.poster_path,
        rating=item.vote_average,
        country=item.country if isinstance(item, DiscoverItem) else None,
        in_library=item.in_library,
        marker=follow_marker(item.follow_level) if item.on_watchlist else None,
    )


def level_of(item: WatchlistItem) -> FollowLevel:
    state = item.follow or item.movie
    is_paused = state is not None and state.paused
    return FollowLevel.of(item.kind is not WatchlistKind.FOLLOWING or is_paused)


def from_watchlist(item: WatchlistItem) -> Title:
    return Title(
        media_type=item.media_type,
        tmdb_id=item.tmdb_id,
        title=item.title,
        year=item.year,
        overview=item.overview,
        poster_path=item.poster_path,
        in_library=item.in_library,
        marker=follow_marker(level_of(item)),
    )


def from_followed(entry: FollowedTitle) -> Title:
    return Title(
        media_type=entry.media_type,
        tmdb_id=entry.tmdb_id,
        title=entry.title,
        year=entry.year,
        poster_path=entry.poster_path,
        country=entry.country,
        marker=follow_marker(entry.level),
    )


def from_job(job: JobView) -> Title:
    return Title(
        media_type=job.media_type,
        tmdb_id=job.tmdb_id,
        title=job.resolved_title or job.release_name,
        year=str(job.resolved_year) if job.resolved_year else None,
        season=job.season,
        episode=job.episode,
    )


def from_library(item: LibraryTitle) -> Title:
    return Title(
        media_type=item.media_type,
        tmdb_id=item.tmdb_id,
        title=item.title,
        year=str(item.year) if item.year else None,
        in_library=True,
    )
