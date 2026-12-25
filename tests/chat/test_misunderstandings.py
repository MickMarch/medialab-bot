"""What two reviews found: titles read wrongly, and answers that misled."""

import logging
from unittest.mock import MagicMock

import discord
import httpx
import pytest
from medialab_contracts import (
    FollowLevel,
    FollowStartMode,
    MediaType,
    WatchlistResponse,
)

from medialab_bot.client import OrchestratorClient
from medialab_bot.embeds import jobs_embed
from medialab_bot.format import as_text
from medialab_bot.main import quiet_loggers
from medialab_bot.schemas.jobs import JobsResponse
from medialab_bot.schemas.tmdb import TmdbSearchResponse, TmdbSearchResult
from tests.chat.gateway import (
    BEAR,
    followed_show,
    job,
    library_titles,
    torrent,
    torrents,
)

CATALOGUE = [
    (78, "Blade Runner", "1982", "movie"),
    (335984, "Blade Runner 2049", "2017", "movie"),
    (297762, "Wonder Woman", "2017", "movie"),
    (464052, "Wonder Woman 1984", "2020", "movie"),
    (37165, "The Truman Show", "1998", "movie"),
    (900, "Truman", "1995", "movie"),
    (1551, "Hey Arnold!", "1996", "tv"),
    (218539, "Arnold", "2023", "tv"),
    (BEAR, "The Bear", "2022", "tv"),
]


@pytest.fixture
def tmdb(mock_client) -> None:
    """Finds a title that holds every word, as TMDB does; a year is no word of it."""

    def search(query: str) -> TmdbSearchResponse:
        words = query.casefold().split()
        found = [
            TmdbSearchResult(
                tmdb_id=tmdb_id,
                title=title,
                year=year,
                media_type=kind,
                overview="x",
                vote_average=1.0,
                poster_path=None,
            )
            for tmdb_id, title, year, kind in CATALOGUE
            if all(word in title.casefold().split() or word in title.casefold() for word in words)
        ]
        return TmdbSearchResponse(status="success", message="", data=found)

    mock_client.search_tmdb.side_effect = search


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("download blade runner 2049 in 4k", "Blade Runner 2049 (2017)"),
        ("blade runner 2049 1080p", "Blade Runner 2049 (2017)"),
        ("download blade runner 1982", "Blade Runner (1982)"),
        ("follow wonder woman 1984 in 4k", "Wonder Woman 1984 (2020)"),
        ("download truman show", "The Truman Show (1998)"),
        ("hey arnold season 2", "Hey Arnold! (1996), season 2"),
        ("hey bot download the bear season 2 please", "The Bear (2022), season 2"),
    ],
)
async def test_the_whole_name_wins(tmdb, mock_client, mick, text, title) -> None:
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[])
    assert title in (await mick.write(text)).text


async def test_a_year_that_does_not_fit_is_asked_about(tmdb, mick) -> None:
    answer = await mick.write("download blade runner 1990")
    assert answer.content == "Which one?"


@pytest.mark.parametrize("name", ["Blade Runner 2049", "Wonder Woman 1984", "The Truman Show"])
async def test_such_a_name_is_found_in_the_library(mock_client, mick, name) -> None:
    movie = library_titles()[0].model_copy(update={"title": name, "year": 2000})
    mock_client.list_library.return_value.titles = [movie]
    assert "In Jellyfin" in (await mick.write(f"do i have {name.lower()}")).text
    assert "cannot be undone" in (await mick.write(f"delete {name.lower()}")).text


async def test_a_long_error_does_not_silence_the_list(mock_client, mick) -> None:
    long = [job(id=str(n), status="FAILED", last_error="e" * 3000) for n in range(40)]
    long[0].resolved_title = "t" * 300
    mock_client.list_jobs.return_value = JobsResponse(status="success", jobs=long)
    assert "more not shown" in (await mick.write("what failed")).text
    embed = jobs_embed(long)
    assert all(len(f.name) <= 256 and len(f.value) <= 1024 for f in embed.fields)


async def test_an_answer_discord_refuses_is_not_silence(mock_client, mick) -> None:
    said = []

    async def send(content: str = "", **parts) -> None:
        if "embed" in parts:
            raise discord.HTTPException(MagicMock(status=400), "too large")
        said.append(content)

    mick._send = send
    with pytest.raises(IndexError):
        await mick.write("storage")
    assert "Something went wrong" in said[0]


async def test_a_job_of_another_season_is_not_meant(mock_client, mick) -> None:
    first = job(
        media_type=MediaType.SHOW, tmdb_id=BEAR, resolved_title="The Bear", resolved_year=2022
    )
    first.season = 1
    mock_client.list_jobs.return_value = JobsResponse(status="success", jobs=[first])
    assert "no finished download" in (await mick.write("redo the bear season 2")).text
    assert "Season 2" in "|".join((await mick.write("is the bear season 2 done")).options) or (
        "season 2" in mick.last.text
    )
    assert "DONE" not in mick.last.text
    assert "The Bear, season 1 (show)" in (await mick.write("is the bear season 1 done")).text


@pytest.mark.parametrize(
    ("text", "button", "call"),
    [
        ("pause the beer", "Updates only", "pause_follow"),
        ("resume the beer", "Download automatically", "resume_follow"),
        ("check the beer", "Check now", "check_follow"),
    ],
)
async def test_a_near_miss_is_asked_about(mock_client, mick, text, button, call) -> None:
    asked = await mick.write(text)
    assert "Do you mean **The Bear (2022)**?" in asked.text
    getattr(mock_client, call).assert_not_awaited()
    await mick.press(button)
    getattr(mock_client, call).assert_awaited_once()


async def test_a_number_means_the_season_or_episode(mock_client, mick) -> None:
    await mick.write("show me versions of the bear")
    await mick.write("2")
    assert mock_client.search_torrents.await_args.kwargs["season"] == 2
    await mick.write("delete the bear")
    assert "season 1" in (await mick.write("1")).text


async def test_the_resolution_may_come_last(mock_client, mick) -> None:
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[])
    await mick.write("follow the bear from season 3 in 4k")
    await mick.press("Follow")
    request = mock_client.follow.await_args.args[2]
    assert (request.start.mode, request.start.season) == (FollowStartMode.FROM, 3)
    assert request.resolution == "4K"


async def test_follow_with_a_season_starts_there(mock_client, mick) -> None:
    await mick.write("follow the bear season 2")
    await mick.press("Save")
    assert mock_client.follow.await_args.args[2].start.season == 2


async def test_a_resolution_goes_with_a_pick_and_with_it(mock_client, mick) -> None:
    await mick.write("dune")
    listed = await mick.write("download the first one in 4k")
    assert listed.options == ["4K - Dune.2021.2160p.WEB"]
    await mick.write("get out")
    await mick.write("in 4k")
    assert mock_client.search_torrents.await_args.args[0] == "Get Out 2017"


async def test_an_episode_without_a_season_is_kept(mock_client, mick) -> None:
    await mick.write("download the bear episode 2")
    assert "season 1, episode 2" in (await mick.write("season 1")).text
    await mick.write("download the bear episode 2")
    assert "season 2, episode 2" in (await mick.pick("Season 2")).text
    listed = await mick.write("delete the bear episode 1")
    assert listed.options == ["S01E01.mkv", "S02E01.mkv"]


@pytest.mark.parametrize(
    "text", ["stop auto download of the bear", "turn off auto download for the bear"]
)
async def test_stop_auto_download_of(mick, text) -> None:
    assert "Stop following **The Bear (2022)**?" in (await mick.write(text)).text


async def test_pause_auto_download_of(mick) -> None:
    assert "updates only" in (await mick.write("pause auto download of the bear")).text


async def test_a_new_list_ends_the_talk_about_the_last_title(mick) -> None:
    await mick.write("get out")
    await mick.write("dune")
    assert "Which title?" in (await mick.write("download season 2")).text


async def test_a_movie_has_no_seasons(mick) -> None:
    await mick.write("get out")
    assert "is a movie" in (await mick.write("download season 2")).text


async def test_delete_the_second_episode_of_a_list(mock_client, mick) -> None:
    await mick.write("episodes of the bear season 2")
    await mick.write("delete the first one")
    selection = mock_client.library_deletion_plan.await_args.args[0]
    assert (selection.season, selection.episode) == (2, 1)


async def test_options_of_a_listed_title_do_not_overwrite_it(mock_client, mick) -> None:
    paused = followed_show()
    paused.follow.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[paused])
    mock_client.follow.side_effect = None
    mock_client.follow.return_value = paused
    await mick.write("my watchlist")
    await mick.write("1")
    form = await mick.press("Options")
    assert form.options == ["Download automatically", "Updates only"]
    assert "updates only" in (await mick.press("Save")).text
    assert mock_client.follow.await_args.args[2].level is FollowLevel.UPDATES
    mock_client.add_to_watchlist.assert_not_awaited()


async def test_a_release_name_cannot_hold_a_link(mock_client, mick) -> None:
    name = "[SubsPlease] [Dune](https://evil.example)"
    mock_client.search_torrents.return_value = torrents({"1080p": [torrent(name)]})
    await mick.write("show me versions of dune 2021")
    asked = await mick.write("1")
    assert r"\[SubsPlease\] \[Dune\](https://evil.example)" in asked.text
    assert as_text("a\\[b](c)") == r"a\\\[b\](c)"


async def test_a_long_plan_is_whole(mock_client, mick) -> None:
    plan = mock_client.library_deletion_plan.side_effect

    def long(selection):
        made = plan(selection)
        made.files = [f"{n}{'x' * 200}.mkv" for n in range(30)]
        made.following = True
        return made

    mock_client.library_deletion_plan.side_effect = long
    shown = await mick.write("delete dune 2021")
    assert "and 15 more" in shown.text and "It is followed" in shown.text


async def test_the_log_holds_nothing_that_was_searched(caplog) -> None:
    quiet_loggers()
    async with OrchestratorClient("http://gateway", "k") as client:
        client._http = httpx.AsyncClient(
            base_url="http://gateway",
            transport=httpx.MockTransport(lambda _: httpx.Response(500)),
        )
        with caplog.at_level(logging.INFO):
            await client.search_tmdb("private words")
    assert "private" not in caplog.text
