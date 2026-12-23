"""The client builds every gateway path from the shared prefix and sends the shared header."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import (
    API_KEY_HEADER,
    API_PREFIX,
    BestDownloadRequest,
    BotPersonSeenRequest,
    LibraryDeleteRequest,
    LibrarySelection,
    MediaType,
    SeasonFollowMode,
)

from medialab_bot.client import OrchestratorClient
from medialab_bot.schemas.errors import GatewayError


@pytest.fixture
def client() -> OrchestratorClient:
    return OrchestratorClient(base_url="http://gateway", api_key="k")


def test_sends_the_shared_api_key_header(client: OrchestratorClient) -> None:
    assert client._http.headers[API_KEY_HEADER] == "k"


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (lambda c: c.health(), "/health"),
        (lambda c: c.get_transfers(), "/transfers"),
        (lambda c: c.get_storage(), "/storage"),
        (lambda c: c.list_jobs(), "/jobs"),
        (lambda c: c.search_tmdb("x"), "/search/tmdb"),
        (lambda c: c.search_tmdb_movie(1), f"/search/tmdb/{MediaType.MOVIE.value}/1"),
        (lambda c: c.search_tmdb_show(2), f"/search/tmdb/{MediaType.SHOW.value}/2"),
        (lambda c: c.search_torrents("x", MediaType.MOVIE), "/search/torrents"),
        (lambda c: c.get_bot_people(), "/bot/people"),
        (lambda c: c.get_settings(), "/settings"),
        (lambda c: c.title_detail(MediaType.MOVIE, 1), "/titles/movie/1"),
        (lambda c: c.videos(MediaType.SHOW, 2, 3), "/search/tmdb/show/2/videos"),
        (lambda c: c.browse_show(2), "/shows/2"),
        (lambda c: c.search_people("x"), "/search/people"),
        (lambda c: c.person_credits(4), "/people/4"),
        (lambda c: c.watchlist_episodes(2), "/watchlist/show/2/episodes"),
        (lambda c: c.list_library(), "/library"),
        (lambda c: c.library_files("a"), "/library/a/files"),
    ],
)
async def test_get_paths_are_built_from_the_shared_prefix(client, call, expected) -> None:
    client._get = AsyncMock(return_value=None)
    await call(client)
    assert client._get.call_args.args[0] == f"{API_PREFIX}{expected}"


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (lambda c: c.retry_job("j1"), "/jobs/j1/retry"),
        (lambda c: c.pause_follow(MediaType.MOVIE, 1), "/watchlist/movie/1/follow/pause"),
        (lambda c: c.resume_follow(MediaType.SHOW, 1), "/watchlist/show/1/follow/resume"),
        (lambda c: c.check_follow(MediaType.SHOW, 1), "/watchlist/show/1/follow/check"),
        (lambda c: c.retry_movie(1), "/watchlist/movie/1/retry"),
        (
            lambda c: c.decide_season(1, 2, SeasonFollowMode.EPISODES),
            "/watchlist/show/1/seasons/2/decision",
        ),
        (
            lambda c: c.library_deletion_plan(LibrarySelection(item_id="a" * 32)),
            "/library/deletion-plan",
        ),
    ],
)
async def test_post_paths_are_built_from_the_shared_prefix(client, call, expected) -> None:
    client._post = AsyncMock(return_value=None)
    await call(client)
    assert client._post.call_args.args[0] == f"{API_PREFIX}{expected}"


async def test_a_slow_answer_about_a_person_counts_as_none(client, mocker) -> None:
    mocker.patch("medialab_bot.client._people._ANSWER_WITHIN_SECONDS", 0.01)

    async def answer_late(*_, **__) -> dict:
        await asyncio.sleep(0.5)
        return {
            "discord_user_id": "7",
            "username": "mick",
            "display_name": "Mick",
            "state": "approved",
        }

    client._put = answer_late
    names = BotPersonSeenRequest(username="mick", display_name="Mick")
    assert await client.note_bot_person(7, names) is None


async def test_the_person_path_is_built_from_the_shared_prefix(client) -> None:
    client._put = AsyncMock(return_value=None)
    names = BotPersonSeenRequest(username="mick", display_name="Mick")
    await client.note_bot_person(7, names)
    assert client._put.call_args.args[0] == f"{API_PREFIX}/bot/people/7"
    assert client._put.call_args.kwargs["json"] == {"username": "mick", "display_name": "Mick"}


async def test_download_path_is_built_from_the_shared_prefix(client) -> None:
    client._post_or_error = AsyncMock(return_value=None)
    await client.download("magnet:?x", MediaType.SHOW, 5)
    assert client._post_or_error.call_args.args[0] == f"{API_PREFIX}/download"


_DELETE = LibraryDeleteRequest(item_id="a" * 32, fingerprint="f")
_BEST = BestDownloadRequest(media_type=MediaType.MOVIE, tmdb_id=1, title="Dune")


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (lambda c: c.download_best(_BEST), "/download/best"),
        (lambda c: c.redo("j1", "magnet:?x", MediaType.MOVIE, 1, "Dune"), "/jobs/j1/redo"),
        (lambda c: c.delete_from_library(_DELETE), "/library/delete"),
    ],
)
async def test_a_refusal_reaches_the_person(client, call, expected) -> None:
    refusal = GatewayError(code="X", detail="Because.", status_code=409)
    client._post_or_error = AsyncMock(return_value=refusal)
    assert await call(client) is refusal
    assert client._post_or_error.call_args.args[0] == f"{API_PREFIX}{expected}"


async def test_retrying_an_episode_clears_its_submission(client) -> None:
    client._delete_no_content = AsyncMock(return_value=True)
    assert await client.retry_episode(1, 2, 3)
    path = client._delete_no_content.call_args.args[0]
    assert path == f"{API_PREFIX}/watchlist/show/1/episodes/2/3/submission"
