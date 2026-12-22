from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from medialab_contracts import (
    CREDENTIAL_DISCORD_TOKEN,
    CredentialState,
    CredentialStatus,
    DiscoverResponse,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    GenresResponse,
    MediaType,
    NoticeOutcome,
    NoticeResult,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_bot.client import OrchestratorClient
from medialab_bot.schemas.actions import ActionResponse
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.jobs import JobsResponse, JobView
from medialab_bot.schemas.system import DiskUsageResponse, HealthResponse
from medialab_bot.schemas.tmdb import TmdbMediaDetailResponse, TmdbSearchResponse
from medialab_bot.schemas.torrents import TorrentSearchResponse
from medialab_bot.schemas.transfers import MergedTransfersResponse

BASE_URL = "http://localhost:8000"
API_KEY = "test-key"

_JOB = {
    "id": "job-abc",
    "torrent_hash": "abc123",
    "release_name": "Dune.2021.1080p",
    "media_type": "movie",
    "tmdb_id": 438631,
    "status": "DOWNLOAD_SUBMITTED",
    "created_at": "2026-06-26T00:00:00+00:00",
    "updated_at": "2026-06-26T00:00:00+00:00",
}


@pytest.fixture
def client():
    return OrchestratorClient(base_url=BASE_URL, api_key=API_KEY)


def _mock_response(status_code: int, payload: dict | None = None) -> MagicMock:
    r = MagicMock()
    r.status_code = status_code
    if payload is not None:
        r.json.return_value = payload
    return r


# --- infrastructure ---


@pytest.mark.asyncio
async def test_api_key_set_in_headers(client):
    assert client._http.headers.get("x-api-key") == API_KEY


@pytest.mark.asyncio
async def test_context_manager_closes_client():
    async with OrchestratorClient(base_url=BASE_URL, api_key=API_KEY) as c:
        assert c is not None
    assert c._http.is_closed


# --- health (aggregated) ---


@pytest.mark.asyncio
async def test_health_returns_aggregated_response_on_200(client):
    payload = {
        "status": "online",
        "uptime_seconds": 55.0,
        "downstream": {"torrent_downloader": True, "medialab_jellyfin": False},
    }
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ):
        result = await client.health()
    assert isinstance(result, HealthResponse)
    assert result.downstream.torrent_downloader is True
    assert result.downstream.medialab_jellyfin is False


@pytest.mark.asyncio
async def test_health_returns_none_on_connect_error(client):
    with patch.object(
        client._http, "get", new=AsyncMock(side_effect=httpx.ConnectError("refused"))
    ):
        assert await client.health() is None


# --- search proxies ---


@pytest.mark.asyncio
async def test_search_tmdb_returns_response_on_200(client):
    payload = {
        "status": "success",
        "message": "",
        "data": [
            {
                "tmdb_id": 1,
                "title": "Dune",
                "year": "2021",
                "media_type": "movie",
                "overview": "Desert planet.",
                "vote_average": 7.9,
                "poster_path": None,
            }
        ],
    }
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ):
        result = await client.search_tmdb("dune")
    assert isinstance(result, TmdbSearchResponse)
    assert result.data[0].title == "Dune"


@pytest.mark.asyncio
async def test_search_tmdb_movie_calls_correct_path(client):
    payload = {"status": "success", "message": "", "data": {}}
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        result = await client.search_tmdb_movie(438631)
    assert isinstance(result, TmdbMediaDetailResponse)
    assert "/api/v1/search/tmdb/movie/438631" in mock_get.call_args.args[0]


@pytest.mark.asyncio
async def test_search_tmdb_show_calls_correct_path(client):
    payload = {"status": "success", "message": "", "data": {}}
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        await client.search_tmdb_show(1396)
    assert "/api/v1/search/tmdb/show/1396" in mock_get.call_args.args[0]


@pytest.mark.asyncio
async def test_search_torrents_passes_query_and_media_type(client):
    payload = {"status": "success", "message": "", "data": {}}
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        result = await client.search_torrents("dune", MediaType.MOVIE)
    assert isinstance(result, TorrentSearchResponse)
    params = mock_get.call_args.kwargs.get("params", {})
    assert params.get("query") == "dune"
    assert params.get("media_type") == "movie"
    assert "season" not in params
    assert "episode" not in params


@pytest.mark.asyncio
async def test_search_torrents_passes_season_and_episode(client):
    payload = {"status": "success", "message": "", "data": {}}
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        await client.search_torrents("the wire", MediaType.SHOW, season=2, episode=5)
    params = mock_get.call_args.kwargs.get("params", {})
    assert params.get("media_type") == "show"
    assert params.get("season") == 2
    assert params.get("episode") == 5


# --- download (gateway body: media_type + tmdb_id, no save_path) ---


@pytest.mark.asyncio
async def test_download_returns_job_on_202(client):
    payload = {"status": "success", "job": _JOB}
    with patch.object(
        client._http, "post", new=AsyncMock(return_value=_mock_response(202, payload))
    ):
        result = await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 438631)
    assert isinstance(result, DownloadResponse)
    assert result.job.torrent_hash == "abc123"


@pytest.mark.asyncio
async def test_download_sends_media_type_and_tmdb_id(client):
    payload = {"status": "success", "job": _JOB}
    mock_post = AsyncMock(return_value=_mock_response(202, payload))
    with patch.object(client._http, "post", new=mock_post):
        await client.download("magnet:?xt=urn:btih:abc", MediaType.SHOW, 1396)
    body = mock_post.call_args.kwargs.get("json", {})
    assert body == {
        "source_url": "magnet:?xt=urn:btih:abc",
        "media_type": "show",
        "tmdb_id": 1396,
        "release_name": "",
    }
    assert "save_path" not in body


@pytest.mark.asyncio
async def test_download_sends_torrent_file_url_as_source_url(client):
    payload = {"status": "success", "job": _JOB}
    mock_post = AsyncMock(return_value=_mock_response(202, payload))
    torrent_url = "https://www.torlock.com/tor/1924049.torrent"
    with patch.object(client._http, "post", new=mock_post):
        await client.download(torrent_url, MediaType.SHOW, 42)
    assert mock_post.call_args.kwargs["json"]["source_url"] == torrent_url


@pytest.mark.asyncio
async def test_download_returns_the_gateway_error_on_an_error_envelope(client):
    body = {"status": "error", "code": "SOURCE_UNREACHABLE", "detail": "Source down; retry."}
    with patch.object(client._http, "post", new=AsyncMock(return_value=_mock_response(503, body))):
        result = await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1)
    assert isinstance(result, GatewayError)
    assert result.status_code == 503
    assert result.code == "SOURCE_UNREACHABLE"
    assert result.detail == "Source down; retry."


@pytest.mark.asyncio
async def test_download_returns_none_on_a_non_json_error(client):
    response = _mock_response(503)
    response.json.side_effect = ValueError("not json")
    with patch.object(client._http, "post", new=AsyncMock(return_value=response)):
        assert await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1) is None


@pytest.mark.asyncio
async def test_download_returns_none_on_an_unparseable_error_body(client):
    with patch.object(
        client._http, "post", new=AsyncMock(return_value=_mock_response(503, {"oops": 1}))
    ):
        assert await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1) is None


@pytest.mark.asyncio
async def test_download_returns_none_on_a_transport_error(client):
    with patch.object(client._http, "post", new=AsyncMock(side_effect=httpx.ConnectError("x"))):
        assert await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1) is None


@pytest.mark.asyncio
async def test_download_returns_none_on_non_202(client):
    with patch.object(client._http, "post", new=AsyncMock(return_value=_mock_response(503))):
        assert await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1) is None


# --- transfers (merged) ---


@pytest.mark.asyncio
async def test_get_transfers_returns_merged_response(client):
    payload = {
        "status": "success",
        "transfers": {"status": "success", "message": "", "data": []},
        "jobs": [_JOB],
    }
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ):
        result = await client.get_transfers()
    assert isinstance(result, MergedTransfersResponse)
    assert len(result.jobs) == 1


# --- storage (no path param) ---


@pytest.mark.asyncio
async def test_get_storage_sends_no_path_param(client):
    payload = {
        "status": "success",
        "path": "/media",
        "total_gb": 2000.0,
        "used_gb": 800.0,
        "free_gb": 1200.0,
        "used_percent": 40.0,
    }
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        result = await client.get_storage()
    assert isinstance(result, DiskUsageResponse)
    # No path param: the gateway resolves storage itself (save-path config gone).
    assert "path" not in (mock_get.call_args.kwargs.get("params") or {})


# --- jobs ---


@pytest.mark.asyncio
async def test_list_jobs_returns_response(client):
    payload = {"status": "success", "jobs": [_JOB]}
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ):
        result = await client.list_jobs()
    assert isinstance(result, JobsResponse)
    assert result.jobs[0].tmdb_id == 438631


@pytest.mark.asyncio
async def test_list_jobs_passes_status_filter(client):
    payload = {"status": "success", "jobs": []}
    mock_get = AsyncMock(return_value=_mock_response(200, payload))
    with patch.object(client._http, "get", new=mock_get):
        await client.list_jobs(status="FAILED")
    assert mock_get.call_args.kwargs.get("params", {}).get("status") == "FAILED"


@pytest.mark.asyncio
async def test_retry_job_calls_correct_path_and_returns_job(client):
    failed_then_retried = {**_JOB, "status": "STOP_SEEDING"}
    mock_post = AsyncMock(return_value=_mock_response(200, failed_then_retried))
    with patch.object(client._http, "post", new=mock_post):
        result = await client.retry_job("job-abc")
    assert isinstance(result, JobView)
    assert "/api/v1/jobs/job-abc/retry" in mock_post.call_args.args[0]
    assert result.status == "STOP_SEEDING"


@pytest.mark.asyncio
async def test_retry_job_returns_none_on_error(client):
    with patch.object(client._http, "post", new=AsyncMock(return_value=_mock_response(404))):
        assert await client.retry_job("nope") is None


# --- stop-seeding ---


@pytest.mark.asyncio
async def test_stop_seeding_posts_and_parses(client):
    payload = {"status": "success", "message": "All seeding transfers stopped."}
    with patch.object(
        client._http, "post", new=AsyncMock(return_value=_mock_response(202, payload))
    ) as mock_post:
        result = await client.stop_seeding()
    assert mock_post.call_args.args[0].endswith("/transfers/stop-seeding")
    assert isinstance(result, ActionResponse)
    assert result.message == "All seeding transfers stopped."


@pytest.mark.asyncio
async def test_stop_seeding_returns_none_on_error(client):
    with patch.object(client._http, "post", new=AsyncMock(return_value=_mock_response(502))):
        assert await client.stop_seeding() is None


# --- deletion ---


@pytest.mark.asyncio
async def test_deletion_plan_gets_and_parses(client):
    payload = {
        "status": "success",
        "job_id": "j1",
        "torrent": True,
        "download_folder": "/media/Movies/X",
        "placed_paths": [],
        "scan_path": None,
        "refused": None,
    }
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ) as mock_get:
        plan = await client.deletion_plan("j1")
    assert mock_get.call_args.args[0].endswith("/jobs/j1/deletion-plan")
    assert plan is not None and plan.torrent is True


@pytest.mark.asyncio
async def test_delete_job_deletes_and_parses(client):
    with patch.object(
        client._http,
        "delete",
        new=AsyncMock(return_value=_mock_response(200, {**_JOB, "status": "DELETED"})),
    ) as mock_delete:
        job = await client.delete_job("job-abc")
    assert mock_delete.call_args.args[0].endswith("/jobs/job-abc")
    assert job is not None and job.status == "DELETED"


@pytest.mark.asyncio
async def test_delete_job_returns_none_on_409(client):
    with patch.object(client._http, "delete", new=AsyncMock(return_value=_mock_response(409))):
        assert await client.delete_job("job-abc") is None


@pytest.mark.asyncio
async def test_search_torrents_passes_alt_query(client):
    payload = {"status": "success", "message": "", "data": {}}
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ) as mock_get:
        await client.search_torrents("Dune 2021", MediaType.MOVIE, alt_query="dune 2021")
    assert mock_get.call_args.kwargs["params"]["alt_query"] == "dune 2021"


@pytest.mark.asyncio
async def test_download_sends_release_name(client):
    payload = {"status": "success", "job": _JOB}
    with patch.object(
        client._http, "post", new=AsyncMock(return_value=_mock_response(202, payload))
    ) as mock_post:
        await client.download("magnet:?xt=urn:btih:abc", MediaType.MOVIE, 1, "Dune.2021-GRP")
    assert mock_post.call_args.kwargs["json"]["release_name"] == "Dune.2021-GRP"


@pytest.mark.asyncio
async def test_download_sends_season_and_episode_when_scoped(client):
    payload = {"status": "success", "job": _JOB}
    mock_post = AsyncMock(return_value=_mock_response(202, payload))
    with patch.object(client._http, "post", new=mock_post):
        await client.download("magnet:?xt=urn:btih:abc", MediaType.SHOW, 1396, season=2, episode=5)
    body = mock_post.call_args.kwargs["json"]
    assert body["season"] == 2
    assert body["episode"] == 5


@pytest.mark.asyncio
async def test_download_sends_season_only_for_season_scope(client):
    payload = {"status": "success", "job": _JOB}
    mock_post = AsyncMock(return_value=_mock_response(202, payload))
    with patch.object(client._http, "post", new=mock_post):
        await client.download("magnet:?xt=urn:btih:abc", MediaType.SHOW, 1396, season=2)
    body = mock_post.call_args.kwargs["json"]
    assert body["season"] == 2
    assert "episode" not in body


@pytest.mark.asyncio
async def test_download_omits_scope_keys_when_unscoped(client):
    payload = {"status": "success", "job": _JOB}
    mock_post = AsyncMock(return_value=_mock_response(202, payload))
    with patch.object(client._http, "post", new=mock_post):
        await client.download("magnet:?xt=urn:btih:abc", MediaType.SHOW, 1396)
    body = mock_post.call_args.kwargs["json"]
    assert "season" not in body
    assert "episode" not in body


# --- discover and watchlist ---

_DISCOVER = {
    "items": [{"tmdb_id": 1, "media_type": "movie", "title": "Dune", "year": "2021"}],
    "page": 1,
    "total_pages": 3,
    "cached_at": "2026-09-27T00:00:00+00:00",
}
_WATCHLIST_ITEM = {
    "tmdb_id": 1,
    "media_type": "movie",
    "title": "Dune",
    "year": "2021",
    "added_at": "2026-09-27T00:00:00+00:00",
}


@pytest.mark.asyncio
async def test_discover_passes_genre_and_page(client):
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, _DISCOVER))
    ) as mock_get:
        response = await client.discover(MediaType.SHOW, genre=18, page=2)
    assert mock_get.call_args.args[0].endswith("/discover/show")
    assert mock_get.call_args.kwargs["params"] == {"genre": 18, "page": 2}
    assert isinstance(response, DiscoverResponse)
    assert response.items[0].title == "Dune"


@pytest.mark.asyncio
async def test_discover_omits_unset_params(client):
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, _DISCOVER))
    ) as mock_get:
        await client.discover(MediaType.MOVIE)
    assert mock_get.call_args.args[0].endswith("/discover/movie")
    assert mock_get.call_args.kwargs["params"] == {}


@pytest.mark.asyncio
async def test_discover_returns_none_when_tmdb_unavailable(client):
    payload = {"status": "error", "code": "TMDB_UNAVAILABLE", "detail": "down"}
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(503, payload))
    ):
        assert await client.discover(MediaType.MOVIE) is None


@pytest.mark.asyncio
async def test_discover_genres_parses(client):
    payload = {"genres": [{"id": 28, "name": "Action"}]}
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ) as mock_get:
        response = await client.discover_genres(MediaType.SHOW)
    assert mock_get.call_args.args[0].endswith("/discover/show/genres")
    assert isinstance(response, GenresResponse)
    assert response.genres[0].name == "Action"


@pytest.mark.asyncio
async def test_list_watchlist_filters_by_media_type(client):
    payload = {"items": [_WATCHLIST_ITEM]}
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, payload))
    ) as mock_get:
        response = await client.list_watchlist(MediaType.MOVIE)
    assert mock_get.call_args.args[0].endswith("/watchlist")
    assert mock_get.call_args.kwargs["params"] == {"media_type": "movie"}
    assert isinstance(response, WatchlistResponse)
    assert response.items[0].tmdb_id == 1


@pytest.mark.asyncio
async def test_list_watchlist_filters_by_kind(client):
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, {"items": []}))
    ) as mock_get:
        await client.list_watchlist(kind=WatchlistKind.FOLLOWING)
    assert mock_get.call_args.kwargs["params"] == {"kind": "following"}


@pytest.mark.asyncio
async def test_list_watchlist_without_filter(client):
    with patch.object(
        client._http, "get", new=AsyncMock(return_value=_mock_response(200, {"items": []}))
    ) as mock_get:
        await client.list_watchlist()
    assert mock_get.call_args.kwargs["params"] == {}


@pytest.mark.asyncio
async def test_add_to_watchlist_puts_body(client):
    body = WatchlistAddRequest(title="Dune", year="2021", poster_path="/p.jpg", overview="Sand.")
    with patch.object(
        client._http, "put", new=AsyncMock(return_value=_mock_response(200, _WATCHLIST_ITEM))
    ) as mock_put:
        item = await client.add_to_watchlist(MediaType.MOVIE, 1, body)
    assert mock_put.call_args.args[0].endswith("/watchlist/movie/1")
    assert mock_put.call_args.kwargs["json"] == body.model_dump(mode="json")
    assert isinstance(item, WatchlistItem)


@pytest.mark.asyncio
async def test_add_to_watchlist_returns_none_on_error(client):
    body = WatchlistAddRequest(title="Dune")
    with patch.object(client._http, "put", new=AsyncMock(return_value=_mock_response(500))):
        assert await client.add_to_watchlist(MediaType.MOVIE, 1, body) is None


@pytest.mark.asyncio
async def test_remove_from_watchlist_true_on_204(client):
    with patch.object(
        client._http, "delete", new=AsyncMock(return_value=_mock_response(204))
    ) as mock_delete:
        assert await client.remove_from_watchlist(MediaType.SHOW, 7) is True
    assert mock_delete.call_args.args[0].endswith("/watchlist/show/7")


@pytest.mark.asyncio
async def test_remove_from_watchlist_false_on_error(client):
    with patch.object(client._http, "delete", new=AsyncMock(return_value=_mock_response(500))):
        assert await client.remove_from_watchlist(MediaType.SHOW, 7) is False


@pytest.mark.asyncio
async def test_remove_from_watchlist_false_on_network_error(client):
    with patch.object(
        client._http, "delete", new=AsyncMock(side_effect=httpx.ConnectError("boom"))
    ):
        assert await client.remove_from_watchlist(MediaType.SHOW, 7) is False


_FOLLOWED_ITEM = {
    **_WATCHLIST_ITEM,
    "media_type": "show",
    "kind": "following",
    "follow": {
        "start": {"mode": "new_only"},
        "resolution": "1080p",
        "followed_at": "2026-09-27T00:00:00+00:00",
    },
}


@pytest.mark.asyncio
async def test_follow_show_puts_request_body(client):
    body = FollowRequest(start=FollowStart(mode=FollowStartMode.NEW_ONLY))
    with patch.object(
        client._http, "put", new=AsyncMock(return_value=_mock_response(200, _FOLLOWED_ITEM))
    ) as mock_put:
        item = await client.follow_show(7, body)
    assert mock_put.call_args.args[0].endswith("/watchlist/show/7/follow")
    assert mock_put.call_args.kwargs["json"] == body.model_dump(mode="json")
    assert isinstance(item, WatchlistItem)
    assert item.kind is WatchlistKind.FOLLOWING


@pytest.mark.asyncio
async def test_follow_show_returns_none_on_error(client):
    body = FollowRequest(start=FollowStart(mode=FollowStartMode.NEW_ONLY))
    with patch.object(client._http, "put", new=AsyncMock(return_value=_mock_response(404))):
        assert await client.follow_show(7, body) is None


@pytest.mark.asyncio
async def test_unfollow_show_true_on_204(client):
    with patch.object(
        client._http, "delete", new=AsyncMock(return_value=_mock_response(204))
    ) as mock_delete:
        assert await client.unfollow_show(7) is True
    assert mock_delete.call_args.args[0].endswith("/watchlist/show/7/follow")


@pytest.mark.asyncio
async def test_unfollow_show_false_on_error(client):
    with patch.object(client._http, "delete", new=AsyncMock(return_value=_mock_response(500))):
        assert await client.unfollow_show(7) is False


async def test_report_credential_posts_the_state_and_expects_no_content(client):
    state = CredentialState(status=CredentialStatus.INVALID, detail="LoginFailure")
    client._http.post = AsyncMock(return_value=httpx.Response(204))
    assert await client.report_credential(CREDENTIAL_DISCORD_TOKEN, state) is True
    path = client._http.post.await_args.args[0]
    assert path.endswith(f"/credentials/{CREDENTIAL_DISCORD_TOKEN}")
    assert client._http.post.await_args.kwargs["json"]["status"] == "invalid"


async def test_report_credential_is_false_on_any_other_status(client):
    client._http.post = AsyncMock(return_value=httpx.Response(422))
    assert await client.report_credential(CREDENTIAL_DISCORD_TOKEN, CredentialState()) is False


async def test_pending_notices(client):
    notice = {"id": 1, "recipient_id": "42", "content": "x", "nonce": "n"}
    client._http.get = AsyncMock(return_value=httpx.Response(200, json={"notices": [notice]}))
    pending = await client.get_pending_notices()
    assert client._http.get.await_args.args[0].endswith("/notices/pending")
    assert [n.recipient_id for n in pending.notices] == ["42"]


async def test_notice_results_are_posted(client):
    client._http.post = AsyncMock(return_value=httpx.Response(204))
    result = NoticeResult(id=1, outcome=NoticeOutcome.RETRY, error="offline")
    assert await client.report_notice_results([result]) is True
    assert client._http.post.await_args.args[0].endswith("/notices/results")
    assert client._http.post.await_args.kwargs["json"]["results"][0]["outcome"] == "retry"


async def test_notices_on_and_off(client):
    client._http.put = AsyncMock(return_value=httpx.Response(204))
    client._http.delete = AsyncMock(return_value=httpx.Response(204))
    assert await client.turn_notices_on(42) is True
    assert await client.turn_notices_off(42) is True
    assert client._http.put.await_args.args[0].endswith("/notices/recipients/42")
    assert client._http.delete.await_args.args[0].endswith("/notices/recipients/42")


@pytest.mark.parametrize("failure", [httpx.ConnectError("down"), httpx.ReadTimeout("slow")])
async def test_notices_on_is_false_when_the_gateway_is_away(client, failure):
    client._http.put = AsyncMock(side_effect=failure)
    assert await client.turn_notices_on(42) is False


async def test_an_unreadable_notice_is_logged_without_its_content(client, caplog):
    body = {"notices": [{"id": "x", "recipient_id": "42", "content": "Secret Title"}]}
    client._http.get = AsyncMock(return_value=httpx.Response(200, json=body))
    assert await client.get_pending_notices() is None
    assert "PendingNoticesResponse" in caplog.text
    assert "Secret Title" not in caplog.text
