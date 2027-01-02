"""A stand-in gateway with a small library, watchlist and job list."""

import inspect
from datetime import UTC, date, datetime
from unittest.mock import MagicMock

from medialab_contracts import (
    BestDownloadResult,
    BotPerson,
    BotPersonState,
    CastMember,
    CreditKind,
    CreditSort,
    CrewMember,
    DiscoverItem,
    DiscoverResponse,
    EpisodeState,
    FollowLevel,
    FollowStart,
    FollowStartMode,
    FollowState,
    Genre,
    GenresResponse,
    LibraryDeleteResult,
    LibraryDeletionPlan,
    LibraryFile,
    LibraryFilesResponse,
    LibraryTitle,
    LibraryTitlesResponse,
    MediaType,
    MovieFollowState,
    PeopleSearchResponse,
    PersonCredit,
    PersonCreditsPage,
    PersonHit,
    Season,
    SettingSource,
    SettingType,
    SettingView,
    SuiteSettingsResponse,
    TitleDetail,
    UpcomingResponse,
    Video,
    VideosResponse,
    VideoType,
    WatchlistItem,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_bot.client import OrchestratorClient
from medialab_bot.schemas.actions import ActionResponse
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.jobs import JobsResponse, JobView
from medialab_bot.schemas.system import DiskUsageResponse, DownstreamHealth, HealthResponse
from medialab_bot.schemas.tmdb import TmdbSearchResponse, TmdbSearchResult
from medialab_bot.schemas.torrents import TorrentResult, TorrentSearchResponse
from medialab_bot.schemas.transfers import MergedTransfersResponse
from medialab_bot.schemas.watchlist import FollowCheckResponse, FollowedShow

NOW = datetime(2026, 12, 1, tzinfo=UTC)
DUNE, OLD_DUNE, GET_OUT, BEAR = 438631, 841, 419430, 136315
DUNE_ITEM, BEAR_ITEM = "a" * 32, "b" * 32

# What changes something. The level of a followed title, checking and messages are easy to undo.
CHANGING = (
    "add_to_watchlist",
    "deal_with",
    "deal_with_several",
    "accept_found",
    "forget_search",
    "search_with_options",
    "delete_from_library",
    "dismiss_job",
    "done_with",
    "download",
    "download_best",
    "follow",
    "redo",
    "remove_from_watchlist",
    "resume_follow",
    "retry_episode",
    "retry_job",
    "retry_movie",
    "set_setting",
    "stop_seeding",
)

_CATALOGUE = [
    (DUNE, "Dune", "2021", "movie"),
    (OLD_DUNE, "Dune", "1984", "movie"),
    (693134, "Dune: Part Two", "2024", "movie"),
    (GET_OUT, "Get Out", "2017", "movie"),
    (BEAR, "The Bear", "2022", "tv"),
    (999, "The Bear's Tale", "1940", "movie"),
]


def _search(query: str) -> TmdbSearchResponse:
    found = [
        TmdbSearchResult(
            tmdb_id=tmdb_id,
            title=title,
            year=year,
            media_type=kind,
            overview=f"About {title}.",
            vote_average=8.0,
            poster_path=None,
            in_library=tmdb_id in (DUNE, BEAR),
        )
        for tmdb_id, title, year, kind in _CATALOGUE
        if query.casefold() in title.casefold()
    ]
    return TmdbSearchResponse(status="success", message="", data=found)


def job(**changes) -> JobView:
    values = {
        "id": "job-1",
        "torrent_hash": "abc",
        "release_name": "Dune.2021.1080p",
        "media_type": MediaType.MOVIE,
        "tmdb_id": DUNE,
        "resolved_title": "Dune",
        "resolved_year": 2021,
        "status": "DONE",
        "created_at": "2026-12-01T00:00:00+00:00",
        "updated_at": "2026-12-01T00:00:00+00:00",
    }
    return JobView(**{**values, **changes})


def episodes() -> list[EpisodeState]:
    return [
        EpisodeState(season=1, episode=1, title="System", aired=True, in_library=True),
        EpisodeState(season=1, episode=2, title="Hands", aired=True),
        EpisodeState(season=2, episode=1, title="Beef", aired=True, in_library=True),
        EpisodeState(season=2, episode=2, title="Pasta", aired=False, air_date=date(2027, 1, 1)),
    ]


def show(**changes) -> FollowedShow:
    values = {
        "tmdb_id": BEAR,
        "title": "The Bear",
        "year": "2022",
        "seasons": [Season(season=n, episode_count=2) for n in (0, 1, 2)],
        "episodes": episodes(),
        "in_library": True,
    }
    return FollowedShow(**{**values, **changes})


def followed_show(**changes) -> WatchlistItem:
    values = {
        "tmdb_id": BEAR,
        "media_type": MediaType.SHOW,
        "kind": WatchlistKind.FOLLOWING,
        "title": "The Bear",
        "year": "2022",
        "added_at": NOW,
        "follow": FollowState(start=FollowStart(mode=FollowStartMode.NEW_ONLY), followed_at=NOW),
    }
    return WatchlistItem(**{**values, **changes})


def followed_movie(**changes) -> WatchlistItem:
    values = {
        "tmdb_id": 693134,
        "media_type": MediaType.MOVIE,
        "kind": WatchlistKind.FOLLOWING,
        "title": "Dune: Part Two",
        "year": "2024",
        "added_at": NOW,
        "movie": MovieFollowState(followed_at=NOW),
    }
    return WatchlistItem(**{**values, **changes})


def _saved(media_type: MediaType, tmdb_id: int, request) -> WatchlistItem:
    return WatchlistItem(
        tmdb_id=tmdb_id, media_type=media_type, title=request.title, year=request.year, added_at=NOW
    )


def _followed(media_type: MediaType, tmdb_id: int, request) -> WatchlistItem:
    """As the gateway answers: with what was chosen, and its own default for the rest."""
    chosen = request.model_dump(exclude_unset=True)
    paused = chosen.pop("level", None) is FollowLevel.UPDATES
    if media_type is MediaType.SHOW:
        return followed_show(
            tmdb_id=tmdb_id, follow=FollowState(followed_at=NOW, paused=paused, **chosen)
        )
    return followed_movie(
        tmdb_id=tmdb_id, movie=MovieFollowState(followed_at=NOW, paused=paused, **chosen)
    )


def library_titles() -> list[LibraryTitle]:
    return [
        LibraryTitle(
            item_id=DUNE_ITEM,
            media_type=MediaType.MOVIE,
            title="Dune",
            year=2021,
            tmdb_id=DUNE,
            path="E:\\Movies\\Dune (2021)\\Dune (2021).mkv",
            size_bytes=8_000_000_000,
            resolution="1080p",
        ),
        LibraryTitle(
            item_id=BEAR_ITEM,
            media_type=MediaType.SHOW,
            title="The Bear",
            year=2022,
            tmdb_id=BEAR,
            path="E:\\Shows\\The Bear (2022)",
            size_bytes=4_000_000_000,
            episode_count=2,
        ),
    ]


def _library_files(item_id: str) -> LibraryFilesResponse:
    dune, bear = library_titles()
    if item_id == DUNE_ITEM:
        return LibraryFilesResponse(title=dune, files=[LibraryFile(path=dune.path, size_bytes=8)])
    return LibraryFilesResponse(
        title=bear,
        files=[
            LibraryFile(path=f"E:\\Shows\\The Bear\\S0{n}E01.mkv", season=n, episode=1)
            for n in (1, 2)
        ],
    )


def _plan(selection) -> LibraryDeletionPlan:
    is_dune = selection.item_id == DUNE_ITEM
    return LibraryDeletionPlan(
        **selection.model_dump(),
        title="Dune" if is_dune else "The Bear",
        media_type=MediaType.MOVIE if is_dune else MediaType.SHOW,
        files=["Dune (2021)/Dune (2021).mkv"] if is_dune else ["The Bear/S01E01.mkv"],
        size_bytes=8_000_000_000,
        fingerprint="f1",
        following=not is_dune,
    )


def torrent(name: str = "Dune.2021.1080p.WEB", **changes) -> TorrentResult:
    values = {
        "file_name": name,
        "file_url": f"magnet:?xt=urn:btih:{name}",
        "seeders": 100,
        "leechers": 1,
        "file_size": 8_000_000_000,
    }
    return TorrentResult(**{**values, **changes})


def torrents(groups: dict[str, list[TorrentResult]]) -> TorrentSearchResponse:
    return TorrentSearchResponse(status="success", message="", data=groups)


def web_address(value: str) -> SuiteSettingsResponse:
    setting = SettingView(
        key="web_address",
        value=value,
        default="",
        source=SettingSource.OVERRIDE,
        type=SettingType.STR,
        description="",
        applies="",
    )
    return SuiteSettingsResponse(status="success", services={"medialab-orchestrator": [setting]})


def _discover(media_type: MediaType, genre: int | None = None, page: int | None = None):
    item = DiscoverItem(tmdb_id=1, media_type=media_type, title="Heat", year="1995")
    return DiscoverResponse(items=[item], page=1, total_pages=1, cached_at=NOW)


def _credits(person_id: int, kind: CreditKind) -> PersonCreditsPage:
    return PersonCreditsPage(
        person_id=person_id,
        name="Zendaya",
        credits=[PersonCredit(media_type=MediaType.MOVIE, tmdb_id=DUNE, title="Dune", year="2021")],
        total=1,
        page=1,
        page_size=50,
        sort=CreditSort.POPULAR,
        kind=kind,
    )


def make_gateway() -> MagicMock:
    """Every method that is not set here answers None, like a gateway that is away."""
    client = MagicMock(spec=OrchestratorClient)
    for name, _ in inspect.getmembers(OrchestratorClient, inspect.iscoroutinefunction):
        getattr(client, name).return_value = None
    answers = {
        "health": HealthResponse(
            status="online",
            uptime_seconds=42.0,
            downstream=DownstreamHealth(torrent_downloader=True, medialab_jellyfin=True),
            vpn_interface_bound=True,
        ),
        "note_bot_person": BotPerson(
            discord_user_id="1", username="mick", display_name="Mick", state=BotPersonState.APPROVED
        ),
        "browse_show": show(),
        "watchlist_episodes": show(),
        "upcoming": UpcomingResponse(releases=[], undated=[]),
        "list_watchlist": WatchlistResponse(items=[followed_show(), followed_movie()]),
        "pause_follow": followed_show(),
        "resume_follow": followed_show(),
        "check_follow": FollowCheckResponse(),
        "retry_movie": followed_movie(),
        "remove_from_watchlist": True,
        "retry_episode": True,
        "list_jobs": JobsResponse(
            status="success",
            jobs=[
                job(),
                job(
                    id="job-2",
                    status="NEEDS_ATTENTION",
                    resolved_title="Heat",
                    resolved_year=1995,
                    tmdb_id=1,
                    last_error="stalled",
                ),
            ],
        ),
        "retry_job": job(status="DOWNLOADING"),
        "dismiss_job": job(status="DISMISSED"),
        "list_library": LibraryTitlesResponse(titles=library_titles()),
        "delete_from_library": LibraryDeleteResult(
            title="Dune", files_removed=1, bytes_freed=8_000_000_000
        ),
        "search_torrents": torrents({"4K": [torrent("Dune.2021.2160p.WEB")], "1080p": [torrent()]}),
        "download": DownloadResponse(status="success", job=job()),
        "redo": DownloadResponse(status="success", job=job()),
        "download_best": BestDownloadResult(
            resolution="1080p", job_id="job-9", release_name="Dune.2021.1080p.WEB"
        ),
        "get_storage": DiskUsageResponse(
            status="success",
            path="/media",
            total_gb=2000.0,
            used_gb=800.0,
            free_gb=1200.0,
            used_percent=40.0,
        ),
        "get_transfers": MergedTransfersResponse(
            status="success", transfers={"status": "success", "data": []}, jobs=[]
        ),
        "stop_seeding": ActionResponse(status="success", message="Stopped 2 torrents."),
        "turn_notices_on": True,
        "turn_notices_off": True,
        "get_settings": web_address("http://192.0.2.7:8081"),
        "discover_genres": GenresResponse(genres=[Genre(id=27, name="Horror")]),
        "videos": VideosResponse(
            videos=[Video(key="abc", name="Official Trailer", type=VideoType.TRAILER)]
        ),
        "title_detail": TitleDetail(
            media_type=MediaType.MOVIE,
            tmdb_id=DUNE,
            title="Dune",
            year="2021",
            overview="Sand.",
            cast=[CastMember(person_id=5, name="Zendaya", character="Chani")],
            key_crew=[CrewMember(person_id=6, name="Denis Villeneuve", job="Director")],
        ),
        "search_people": PeopleSearchResponse(
            results=[PersonHit(person_id=5, name="Zendaya")],
            page=1,
            total_pages=1,
            total_results=1,
        ),
    }
    for name, answer in answers.items():
        getattr(client, name).return_value = answer
    for name, make in {
        "search_tmdb": _search,
        "discover": _discover,
        "person_credits": _credits,
        "library_files": _library_files,
        "library_deletion_plan": _plan,
        "add_to_watchlist": _saved,
        "follow": _followed,
    }.items():
        getattr(client, name).side_effect = make
    return client


def changes(client: MagicMock) -> list[str]:
    """The changing calls that were made."""
    return [name for name in CHANGING if getattr(client, name).await_count]
