"""The client builds every gateway path from the shared prefix and sends the shared header."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from medialab_contracts import API_KEY_HEADER, API_PREFIX, BotPersonSeenRequest, MediaType

from medialab_bot.client import OrchestratorClient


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
