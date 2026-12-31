"""Conversations, one or more for each job of the design."""

import logging
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from medialab_contracts import (
    AttentionItem,
    AttentionKind,
    BestDownloadResult,
    DownloadOffer,
    EndedTitle,
    ExistingCopy,
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieFollowRequest,
    MovieFollowState,
    MovieInCinemas,
    MovieQuality,
    MovieReleaseState,
    MovieStage,
    NumberingMode,
    PeopleSearchResponse,
    PersonHit,
    ReleaseKind,
    SubmissionState,
    TitleDetail,
    TitleEnding,
    UndatedTitle,
    UpcomingRelease,
    UpcomingResponse,
    VideosResponse,
    WatchlistKind,
    WatchlistResponse,
)

from medialab_bot.actions.attention import _title as attention_title
from medialab_bot.actions.downloads import (
    DOWNLOAD_FAILED_MESSAGE,
    VPN_NOT_BOUND_MESSAGE,
    DownloadActions,
)
from medialab_bot.actions.part import NO_ANSWER_MESSAGE
from medialab_bot.actions.titles import NO_TITLE_YET_MESSAGE, TitleActions
from medialab_bot.commands import HELP_TEXT, MISSED_TEXT
from medialab_bot.embeds import follow_marker
from medialab_bot.memory import REMEMBERED_SECONDS, Memory
from medialab_bot.releases import day_text, local_today, showtimes_url
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.jobs import JobsResponse
from medialab_bot.schemas.watchlist import FollowCheckResponse
from medialab_bot.tally import Kind, Tally
from medialab_bot.titles import Title
from medialab_bot.views.menu import MENU_TEXT
from tests.chat.gateway import (
    BEAR,
    DUNE,
    GET_OUT,
    NOW,
    changes,
    episodes,
    followed_movie,
    followed_show,
    job,
    library_titles,
    show,
    torrent,
    torrents,
    web_address,
)
from tests.chat.person import Person


def _refusal(code: str, detail: str = "The reason.") -> GatewayError:
    return GatewayError(code=code, detail=detail, status_code=409)


# --- finding ---


async def test_a_title_shows_a_list_and_a_pick_its_card(mick) -> None:
    listed = await mick.write("dune")
    assert "Results for **dune**" in listed.text
    assert listed.options == ["Dune (2021)", "Dune (1984)", "Dune: Part Two (2024)"]
    card = await mick.pick("Dune (2021)")
    assert "Dune (2021)" in card.text and "About Dune." in card.text
    assert card.buttons == ["Choose a version", "Cast", "Trailer"]


async def test_a_show_card_has_episodes(mick) -> None:
    await mick.write("the bear")
    assert (await mick.write("the first one")).buttons[-1] == "Episodes"


async def test_a_year_goes_straight_to_the_title(mick) -> None:
    assert "Dune (1984)" in (await mick.write("dune 1984")).text


async def test_a_title_that_reads_like_a_command_wins(mock_client, mick) -> None:
    card = await mick.write("get out")
    assert "About Get Out." in card.text
    mock_client.search_tmdb.assert_awaited_with("get out")


async def test_a_command_offers_to_search_for_it_instead(mick) -> None:
    answer = await mick.write("popular")
    assert answer.buttons == ["Movies", "Shows", 'Search "popular" instead']
    assert MISSED_TEXT in (await mick.press('Search "popular" instead')).text


async def test_nothing_found_says_so_with_examples_and_the_menu(mick) -> None:
    answer = await mick.write("xyzzy")
    assert answer.content == MISSED_TEXT
    assert "Popular" in answer.buttons


async def test_a_search_without_an_answer_is_told_apart(mock_client, mick) -> None:
    mock_client.search_tmdb.side_effect = None
    assert (await mick.write("dune")).content == NO_ANSWER_MESSAGE


async def test_a_title_cannot_format_the_reply(mock_client, mick) -> None:
    await mick.write("download **x**")
    assert r"\*\*x\*\*" in mick.last.text


async def test_cast_and_a_persons_titles(mock_client, mick) -> None:
    cast = await mick.write("who is in dune 2021")
    assert "Zendaya" in cast.text and "Chani" in cast.text
    assert cast.options == ["Denis Villeneuve", "Zendaya"]
    works = await mick.pick("Zendaya")
    assert "Movies and shows with Zendaya" in works.text
    assert works.options == ["Dune (2021)"]


async def test_movies_with_someone(mock_client, mick) -> None:
    assert "Movies with Zendaya" in (await mick.write("movies with zendaya")).text


async def test_several_people_of_a_name(mock_client, mick) -> None:
    people = [PersonHit(person_id=n, name=f"Chris {n}", known_for=["Heat"]) for n in (1, 2)]
    mock_client.search_people.return_value = PeopleSearchResponse(
        results=people, page=1, total_pages=1, total_results=2
    )
    assert (await mick.write("who is chris")).options == ["Chris 1", "Chris 2"]


async def test_trailer(mock_client, mick) -> None:
    assert "https://www.youtube.com/watch?v=abc" in (await mick.write("trailer for dune 2021")).text
    mock_client.videos.return_value = VideosResponse(videos=[])
    assert "no trailer" in (await mick.write("trailer for dune 2021")).text


# --- downloading ---


async def test_download_asks_which_then_shows_then_starts(mock_client, mick) -> None:
    assert (await mick.write("download dune")).content == "Which one?"
    asked = await mick.write("1")
    assert "Add **Dune (2021)**" in asked.text
    assert changes(mock_client) == []
    done = await mick.press("Add to Library")
    assert "Adding **" in done.text
    request = mock_client.download_best.await_args.args[0]
    assert (request.tmdb_id, request.year, request.existing) == (DUNE, 2021, ExistingCopy.ASK)
    assert asked.buttons == [], "a second press must not start a second download"


async def test_download_a_season(mock_client, mick) -> None:
    asked = await mick.write("download the bear season 2")
    assert "The Bear (2022), season 2" in asked.text
    assert "One episode" in asked.buttons
    await mick.press("Add to Library")
    request = mock_client.download_best.await_args.args[0]
    assert (request.season, request.episode) == (2, None)


async def test_download_a_show_asks_for_the_season(mock_client, mick) -> None:
    asked = await mick.write("download the bear")
    assert asked.options == ["Season 1", "Season 2", "New episodes from now on"]
    assert "season 2" in (await mick.pick("Season 2")).text
    episode = await mick.press("One episode")
    assert episode.options == ["1. Beef", "2. Pasta"]
    assert "season 2, episode 1" in (await mick.pick("Beef")).text
    assert changes(mock_client) == []


async def test_a_second_copy_is_asked_about(mock_client, mick) -> None:
    mock_client.download_best.return_value = _refusal("COPY_IN_LIBRARY", "There is a copy.")
    await mick.write("download dune 2021")
    asked = await mick.press("Add to Library")
    assert asked.content == "There is a copy."
    assert asked.buttons == ["Keep both", "Replace"]
    mock_client.download_best.return_value = BestDownloadResult(resolution="1080p", job_id="j")
    await mick.press("Replace")
    assert mock_client.download_best.await_args.args[0].existing is ExistingCopy.REPLACE


async def test_a_lower_resolution_is_offered_and_keeps_the_answer(mock_client, mick) -> None:
    mock_client.download_best.return_value = BestDownloadResult(
        resolution="1080p",
        offer=DownloadOffer(
            release_name="Dune.720p",
            source_url="magnet:x",
            resolution="720p",
            size_bytes=1,
            seeders=9,
        ),
    )
    await mick.write("download dune 2021")
    offered = await mick.press("Add to Library")
    assert "No 1080p found" in offered.text and "720p" in offered.text
    assert mock_client.download.await_count == 0
    await mick.press("Add 720p")
    assert mock_client.download.await_args.args[0] == "magnet:x"


@pytest.mark.parametrize(
    ("result", "words"),
    [
        (BestDownloadResult(resolution="1080p", not_out_yet=True), "not out at home yet"),
        (BestDownloadResult(resolution="1080p"), "no good copy right now"),
        (_refusal("SOURCE_UNREACHABLE"), "The reason."),
        (_refusal("OTHER"), DOWNLOAD_FAILED_MESSAGE),
        (None, DOWNLOAD_FAILED_MESSAGE),
    ],
)
async def test_what_became_of_a_download(mock_client, mick, result, words) -> None:
    mock_client.download_best.return_value = result
    await mick.write("download dune 2021")
    assert words in (await mick.press("Add to Library")).text


async def test_an_unbound_vpn_is_named(mock_client, mick) -> None:
    mock_client.download_best.return_value = None
    mock_client.health.return_value.vpn_interface_bound = False
    await mick.write("download dune 2021")
    assert (await mick.press("Add to Library")).content == VPN_NOT_BOUND_MESSAGE


async def test_choose_a_version(mock_client, mick) -> None:
    await mick.write("show me versions of dune 2021")
    assert mick.last.options == ["4K - Dune.2021.2160p.WEB", "1080p - Dune.2021.1080p.WEB"]
    await mick.pick("1080p")
    call = mock_client.download.await_args
    assert call.args[1:] == (MediaType.MOVIE, DUNE, "Dune.2021.1080p.WEB")


async def test_naming_a_version_only_asks(mock_client, mick) -> None:
    await mick.write("show me versions of dune 2021")
    asked = await mick.write("the second one")
    assert "Add **Dune.2021.1080p.WEB**?" in asked.text
    assert changes(mock_client) == []
    await mick.press("Add to Library")
    assert changes(mock_client) == ["download"]


async def test_a_resolution_in_the_message(mock_client, mick) -> None:
    await mick.write("download dune 2021 in 4k")
    assert mick.last.options == ["4K - Dune.2021.2160p.WEB"]
    await mick.write("download dune 2021 in 720p")
    assert "Nothing in 720p" in mick.last.text
    assert len(mick.last.options) == 2


async def test_versions_of_other_titles_are_left_out(mock_client, mick) -> None:
    other = torrent("Dune.World.1080p", title_match=False)
    mock_client.search_torrents.return_value = torrents({"1080p": [other, torrent()]})
    await mick.write("show me versions of dune 2021")
    assert mick.last.options == ["1080p - Dune.2021.1080p.WEB"]
    mock_client.search_torrents.return_value = torrents({"1080p": [other]})
    await mick.write("show me versions of dune 2021")
    assert "read the names" in mick.last.text


async def test_the_written_name_is_searched_as_well(mock_client, mick) -> None:
    await mick.write("show me versions of dune: part")
    assert mock_client.search_torrents.await_args.kwargs["alt_query"] == "dune: part 2024"


async def test_choosing_for_a_show_offers_the_whole_series(mock_client, mick) -> None:
    await mick.write("the bear")
    await mick.pick("The Bear (2022)")
    await mick.press("Choose a version")
    assert mick.last.options == [
        "Season 1",
        "Season 2",
        "Whole series",
        "New episodes from now on",
    ]
    await mick.pick("Whole series")
    assert mock_client.search_torrents.await_args.kwargs["season"] is None
    await mick.write("season 2")
    await mick.press("Choose a version")
    assert mock_client.search_torrents.await_args.kwargs["season"] == 2


# --- memory ---


async def test_it_remembers_what_it_is_about(mock_client, mick) -> None:
    await mick.write("the bear")
    await mick.write("the first one")
    assert "season 2" in (await mick.write("season 2")).text
    assert "season 2, episode 1" in (await mick.write("episode 1")).text
    assert "episode 1" in (await mick.write("download it")).text
    assert "Coming Up" in (await mick.write("follow it")).text


async def test_it_forgets_after_half_an_hour(mock_client, mock_config) -> None:
    now = [0.0]
    mick = Person(mock_client, mock_config, memory=Memory(clock=lambda: now[0]))
    await mick.write("dune 2021")
    now[0] = REMEMBERED_SECONDS + 1
    assert (await mick.write("download it")).content == NO_TITLE_YET_MESSAGE


async def test_two_people_do_not_mix(mock_client, mock_config) -> None:
    memory = Memory()
    mick = Person(mock_client, mock_config, user_id=1, memory=memory)
    leon = Person(mock_client, mock_config, user_id=2, memory=memory)
    await mick.write("dune 2021")
    await leon.write("the bear season 2")
    assert "Dune (2021)" in (await mick.write("download it")).text
    assert "The Bear" in (await leon.write("download it")).text


async def test_a_number_past_the_list_is_a_title(mock_client, mick) -> None:
    await mick.write("dune")
    await mick.write("1917")
    mock_client.search_tmdb.assert_awaited_with("1917")


async def test_cancel_forgets(mick) -> None:
    await mick.write("dune 2021")
    await mick.write("cancel")
    assert (await mick.write("download it")).content == NO_TITLE_YET_MESSAGE


async def test_it_is_a_title_without_a_command(mock_client, mick) -> None:
    await mick.write("dune 2021")
    await mick.write("It")
    mock_client.search_tmdb.assert_awaited_with("It")


# --- popular ---


async def test_popular_by_genre(mock_client, mick) -> None:
    listed = await mick.write("popular horror movies")
    assert "Popular movies: Horror" in listed.text
    assert mock_client.discover.await_args.kwargs["genre"] == 27
    assert "no such genre" in (await mick.write("popular western movies")).text


async def test_popular_can_be_narrowed(mock_client, mick) -> None:
    await mick.write("popular movies")
    await mick.pick("Horror")
    assert "Popular movies: Horror" in mick.last.text


# --- following ---


async def test_the_watchlist(mick) -> None:
    listed = await mick.write("my watchlist")
    assert listed.options == ["The Bear (2022)", "Dune: Part Two (2024)"]
    assert "coming, no date yet" in listed.text


async def test_add_a_movie(mock_client, mick) -> None:
    form = await mick.write("add dune 2021 to auto download")
    assert "in your library already" in form.text
    await mick.pick("Cam until then")
    await mick.pick("4K")
    assert changes(mock_client) == []
    done = await mick.press("Add to Library")
    assert mock_client.follow.await_args.args == (
        MediaType.MOVIE,
        DUNE,
        MovieFollowRequest(
            level=FollowLevel.DOWNLOAD, quality=MovieQuality.CAM_FIRST, resolution="4K"
        ),
    )
    assert "on its way: cam until then, 4K" in done.text


async def test_add_a_movie_that_is_out_fetches_it(mock_client, mick) -> None:
    asked = await mick.write("add get out")
    assert "Add **Get Out (2017)** to the library" in asked.text and changes(mock_client) == []
    await mick.press("Add to Library")
    assert changes(mock_client) == ["download_best"]


async def test_add_a_movie_that_is_not_out_waits_for_it(mock_client, mick) -> None:
    mock_client.movie_release.return_value = MovieReleaseState(cinema_date=_in_days(30))
    form = await mick.write("add get out")
    assert "Home release" in form.options
    await mick.press("Add to Library")
    # The settings decide the resolution.
    assert "resolution" not in mock_client.follow.await_args.args[2].model_fields_set
    await mick.write("get out")
    card = await mick.press("Add to Library")
    assert "is on its way: home release, 1080p" in card.text
    assert "download_best" not in changes(mock_client)


async def test_add_one_season(mock_client, mick) -> None:
    await mick.write("add the bear season 2")
    await mick.press("Add to Library")
    request = mock_client.download_best.await_args.args[0]
    assert (request.season, request.episode) == (2, None)


async def test_add_some_seasons_of_a_show(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    form = await mick.write("add the bear")
    assert "Keep adding new episodes: on" in form.buttons
    await mick.pick("Some seasons")
    select = next(i for i in mick.last.view.children if getattr(i, "max_values", 1) > 1)
    assert [o.value for o in select.options if o.default] == ["2"], "the latest is chosen"
    select._values = ["1", "2"]
    await select.callback(mick._interaction(mick.last))
    await mick.press("Keep adding new episodes: on")
    done = await mick.press("Add to Library")
    request = mock_client.follow.await_args.args[2]
    assert (request.start.seasons, request.new_episodes) == ([1, 2], False)
    assert "seasons 1, 2, without new episodes" in done.text


async def test_only_new_episodes_has_no_switch(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("add the bear")
    await mick.press("Keep adding new episodes: on")
    form = await mick.pick("Only new episodes")
    assert not [label for label in form.buttons if label.startswith("Keep adding")]
    await mick.press("Add to Library")
    assert mock_client.follow.await_args.args[2].new_episodes


async def test_a_show_that_is_on_the_list_shows_where_it_stands(mock_client, mick) -> None:
    card = await mick.write("add the bear")
    assert "Adding: only new episodes" in card.text
    assert "Stop adding new episodes" in card.buttons


async def test_stop_adding_the_rest(mock_client, mick) -> None:
    item = followed_show()
    item.follow.start = FollowStart(mode=FollowStartMode.SEASONS, seasons=[1])
    item.follow.new_episodes = False
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item, followed_movie()])
    asked = await mick.write("stop adding the bear")
    assert "Stop adding the rest of **The Bear (2022)**?" in asked.text
    asked = await mick.write("stop adding dune: part two")
    assert asked.buttons[0] == "Remove"


@pytest.mark.parametrize("is_listed", [True, False])
async def test_keep_me_posted(mock_client, mick, is_listed) -> None:
    if not is_listed:
        _nothing_listed(mock_client)
    await mick.write("keep me posted about the bear")
    assert changes(mock_client) == []
    done = await mick.press("Just keep me posted")
    assert "Keeping you posted about **The Bear (2022)**" in done.text
    if is_listed:
        mock_client.pause_follow.assert_awaited_once_with(MediaType.SHOW, BEAR)
    else:
        assert mock_client.follow.await_args.args[2].level is FollowLevel.UPDATES


def _nothing_listed(mock_client) -> None:
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[])


async def test_add_a_show_from_an_episode(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("follow the bear from s02e02")
    await mick.press("Add to Library")
    start = mock_client.follow.await_args.args[2].start
    assert (start.mode, start.season, start.episode) == (FollowStartMode.FROM, 2, 2)


async def test_choose_where_a_show_starts(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("the bear")
    await mick.pick("The Bear (2022)")
    form = await mick.press("Add more of it")
    assert form.options[2:5] == ["The whole show", "Some seasons", "Only new episodes"]
    await mick.pick("From season 2")
    await mick.pick("From episode 2")
    await mick.press("Add to Library")
    start = mock_client.follow.await_args.args[2].start
    assert (start.season, start.episode) == (2, 2)


async def test_a_failed_start_leaves_nothing_behind(mock_client, mick) -> None:
    mock_client.follow.side_effect = None
    await mick.write("follow dune 2021")
    assert "nothing was changed" in (await mick.press("Add to Library")).text
    mock_client.remove_from_watchlist.assert_awaited_once_with(MediaType.MOVIE, DUNE)


async def test_a_failed_start_keeps_what_someone_else_started(mock_client, mick) -> None:
    mock_client.follow.side_effect = None
    mock_client.add_to_watchlist.side_effect = None
    mock_client.add_to_watchlist.return_value = followed_movie(kind=WatchlistKind.FOLLOWING)
    await mick.write("follow dune 2021")
    await mick.press("Add to Library")
    mock_client.remove_from_watchlist.assert_not_awaited()


async def test_options_of_a_listed_show_keep_what_the_web_chose(mock_client, mick) -> None:
    item = followed_show()
    item.follow.numbering = NumberingMode.TMDB
    item.follow.prefer_multi_audio = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    await mick.write("my watchlist")
    await mick.write("1")
    await mick.press("Options")
    await mick.pick("720p")
    await mick.press("Save")
    request = mock_client.follow.await_args.args[2]
    assert isinstance(request, FollowRequest)
    assert (request.resolution, request.numbering, request.prefer_multi_audio) == (
        "720p",
        NumberingMode.TMDB,
        True,
    )


async def test_the_level_and_check_happen_at_once(mock_client, mick) -> None:
    assert (
        "Keeping you posted about **The Bear (2022)**" in (await mick.write("pause the bear")).text
    )
    assert "nothing new" in (await mick.write("check the bear now")).text
    mock_client.check_follow.return_value = FollowCheckResponse(submitted=["S01E02"])
    assert "adding S01E02" in (await mick.write("check the bear")).text


async def test_downloading_again_takes_a_button(mock_client, mick) -> None:
    item = followed_show()
    item.follow.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    asked = await mick.write("resume the bear")
    assert "Add **The Bear (2022)** to the library (only new episodes)?" in asked.text
    assert changes(mock_client) == []
    assert "as soon as there is a good copy" in (await mick.press("Add to Library")).text
    mock_client.resume_follow.assert_awaited_once_with(MediaType.SHOW, BEAR)


async def test_a_title_not_on_the_list(mick) -> None:
    answer = await mick.write("pause heat")
    assert "is not on Coming Up" in answer.text
    assert "Search for it" in answer.buttons


async def test_stop_following_asks(mock_client, mick) -> None:
    await mick.write("stop following the bear")
    assert changes(mock_client) == []
    await mick.press("Stop adding new episodes")
    mock_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, BEAR)


async def test_updates_only_asks_nothing_else(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    mock_client.follow.side_effect = lambda *_: followed_movie(
        movie=MovieFollowState(followed_at=NOW, paused=True)
    )
    form = await mick.write("follow get out")
    assert "1080p" in form.options
    form = await mick.pick("Just keep me posted")
    assert form.options == ["Add to Library", "Just keep me posted"]
    done = await mick.press("Just keep me posted")
    assert mock_client.follow.await_args.args[2].level is FollowLevel.UPDATES
    assert "eeping you posted" in done.text


async def test_a_title_with_updates_only(mock_client, mick) -> None:
    item = followed_show()
    item.follow.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    listed = await mick.write("following")
    assert "eeping you posted" in listed.text
    card = await mick.write("1")
    assert card.buttons == ["Add to Library", "Options", "Stop keeping me posted", "Title"]
    # It asks what to add: so far only news about new episodes was wanted.
    await mick.press("Add to Library")
    await mick.press("Save")
    request = mock_client.follow.await_args.args[2]
    assert (request.start.mode, request.level) == (
        FollowStartMode.BEGINNING,
        FollowLevel.DOWNLOAD,
    )


async def test_adding_a_show_with_news_only_asks_what(mock_client, mick) -> None:
    item = followed_show()
    item.follow.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    form = await mick.write("add the bear")
    assert "Some seasons" in form.options
    item.follow.start = FollowStart(mode=FollowStartMode.SEASONS, seasons=[1])
    await mick.write("add the bear")
    await mick.press("Save")
    assert mock_client.follow.await_args.args[2].start.seasons == [1], "what was chosen stays"


async def test_a_season_in_a_resolution_shows_its_versions(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("add the bear season 2 in 4k")
    searches = mock_client.search_torrents.await_count
    assert searches and changes(mock_client) == []
    form = await mick.write("add it from season 1 in 4k")
    assert mock_client.search_torrents.await_count == searches
    assert "Keep adding new episodes: on" in form.buttons


async def test_what_is_being_added_is_not_added_again(mock_client, mick) -> None:
    asked = await mick.write("add get out")
    running = JobsResponse(status="success", jobs=[job(tmdb_id=GET_OUT, status="DOWNLOADING")])
    mock_client.title_jobs.return_value = running
    assert "being added already" in (await mick.press("Add to Library")).text
    assert "being added already" in (await mick.write("add get out")).text
    card = await mick.write("get out")
    assert "Add to Library" not in card.buttons and "Adding" in card.text
    assert changes(mock_client) == [] and asked is not card


async def test_another_season_can_be_added_meanwhile(mock_client, mick) -> None:
    running = job(media_type=MediaType.SHOW, tmdb_id=BEAR, season=1, status="DOWNLOADING")
    mock_client.title_jobs.return_value = JobsResponse(status="success", jobs=[running])
    assert "being added already" in (await mick.write("add the bear season 1")).text
    await mick.write("add the bear season 2")
    await mick.press("Add to Library")
    assert changes(mock_client) == ["download_best"]


async def test_an_old_form_overwrites_nothing(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("add the bear")
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[followed_show()])
    answer = await mick.press("Add to Library")
    assert "was changed since" in answer.text and changes(mock_client) == []


async def test_an_old_form_brings_nothing_back(mock_client, mick) -> None:
    await mick.write("add the bear")
    await mick.press("Options")
    _nothing_listed(mock_client)
    answer = await mick.press("Save")
    assert "left Coming Up" in answer.text and changes(mock_client) == []


async def test_a_month_keeps_its_capital(mock_client, mick) -> None:
    movie = followed_movie()
    movie.movie.availability.home_date = date(2027, 3, 14)
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[movie])
    assert "Coming 14 March" in (await mick.write("add dune: part two to coming up")).text


async def test_from_a_season_means_downloading(mock_client, mick) -> None:
    item = followed_show()
    item.follow.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    await mick.write("follow the bear from season 2")
    await mick.press("Save")
    assert mock_client.follow.await_args.args[2].level is FollowLevel.DOWNLOAD


def _in_days(days: int) -> date:
    return local_today() + timedelta(days=days)


async def test_upcoming(mock_client, mick) -> None:
    dune = {"tmdb_id": 693134, "media_type": MediaType.MOVIE, "title": "Dune: Part Two"}
    bear = {"tmdb_id": BEAR, "media_type": MediaType.SHOW, "title": "The Bear"}
    mock_client.upcoming.return_value = UpcomingResponse(
        releases=[
            UpcomingRelease(**dune, kind=ReleaseKind.CINEMA, day=_in_days(2)),
            UpcomingRelease(**bear, kind=ReleaseKind.EPISODE, day=_in_days(7), season=5, episode=2),
            UpcomingRelease(**dune, kind=ReleaseKind.HOME, day=_in_days(60)),
            UpcomingRelease(**bear, kind=ReleaseKind.SEASON_START, day=_in_days(90), season=6),
        ],
        in_cinemas=[MovieInCinemas(tmdb_id=GET_OUT, media_type=MediaType.MOVIE, title="Get Out")],
        undated=[
            UndatedTitle(
                tmdb_id=1,
                media_type=MediaType.SHOW,
                title="Severance",
                is_read=True,
                awaited_season=3,
            )
        ],
        ended=[
            EndedTitle(
                tmdb_id=2, media_type=MediaType.SHOW, title="Stick", ending=TitleEnding.CANCELLED
            )
        ],
    )
    shown = await mick.write("upcoming")
    order = [
        "In cinemas now",
        "**Get Out** (movie) - no home release date yet",
        "Next 7 days",
        f"**Dune: Part Two** (movie) - in cinemas {day_text(_in_days(2))}",
        "**The Bear** (show), season 5 episode 2 - ",
        "Later",
        "**Dune: Part Two** (movie) - out at home ",
        "**The Bear** (show), season 6 - starts ",
        "Cancelled or ended",
        "**Stick** (show) - cancelled",
        "No date yet",
        "**Severance** (show) - season 3 announced",
    ]
    places = [shown.text.index(part) for part in order]
    assert places == sorted(places)
    assert shown.options == ["Get Out", "Dune: Part Two", "The Bear", "Stick", "Severance"]
    assert "Coming Up" in (await mick.write("the second one")).text
    assert "Dune" not in (await mick.write("upcoming shows")).text


async def test_a_long_upcoming_list_loses_only_titles_without_a_date(mock_client, mick) -> None:
    show = {"media_type": MediaType.SHOW}
    name = "A Show With A Rather Long Name {}"
    mock_client.upcoming.return_value = UpcomingResponse(
        releases=[],
        undated=[UndatedTitle(**show, tmdb_id=10 + i, title=name.format(i)) for i in range(150)],
        ended=[EndedTitle(**show, tmdb_id=2, title="Stick", ending=TitleEnding.CANCELLED)],
    )
    shown = await mick.write("upcoming")
    assert "**Stick** (show) - cancelled" in shown.text and name.format(50) in shown.text
    assert "There is more than fits here." in shown.text


async def test_nothing_upcoming(mock_client, mick) -> None:
    assert "Nothing is coming up yet" in (await mick.write("upcoming")).text
    mock_client.upcoming.return_value = None
    assert (await mick.write("upcoming")).content == NO_ANSWER_MESSAGE


@pytest.mark.parametrize(
    ("release", "buttons", "words"),
    [
        (MovieReleaseState(out_at_home=True), ["Add to Library", "Choose a version"], ""),
        (
            MovieReleaseState(in_cinemas=True, home_date=_in_days(30)),
            ["Add to Library", "Choose a version", "Just keep me posted", "Showtimes"],
            "Out at home ",
        ),
        (
            MovieReleaseState(cinema_date=_in_days(30)),
            ["Add to Library", "Just keep me posted"],
            "In cinemas ",
        ),
        (
            MovieReleaseState(),
            ["Add to Library", "Choose a version", "Just keep me posted"],
            "",
        ),
        (None, ["Add to Library", "Choose a version", "Just keep me posted"], ""),
    ],
)
async def test_a_movie_has_the_buttons_that_fit(mock_client, mick, release, buttons, words) -> None:
    mock_client.movie_release.return_value = release
    card = await mick.write("get out")
    assert card.buttons == [*buttons, "Cast", "Trailer"]
    assert words in card.text


async def test_showtimes_is_a_plain_search_link(mock_client, mick) -> None:
    mock_client.movie_release.return_value = MovieReleaseState(in_cinemas=True)
    card = await mick.write("get out")
    assert card.button("Showtimes").url == (
        "https://www.google.com/search?q=Get+Out+showtimes+near+me"
    )


async def test_one_tap_on_a_card_starts_at_once(mock_client, mick) -> None:
    card = await mick.write("get out")
    await mick.press("Add to Library")
    assert changes(mock_client) == ["download_best"]
    assert card.buttons == [], "a second press must not start a second download"


async def test_downloading_a_show_asks_for_the_season(mock_client, mick) -> None:
    await mick.write("download the bear")
    await mick.write("2")
    assert "season 2" in mick.last.text and changes(mock_client) == []


async def test_nothing_found_offers_to_add_it_later(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    mock_client.download_best.return_value = BestDownloadResult(resolution="1080p")
    await mick.write("get out")
    await mick.press("Add to Library")
    done = await mick.press("Add it when a good copy appears")
    request = mock_client.follow.await_args.args[2]
    assert request == MovieFollowRequest(level=FollowLevel.DOWNLOAD)
    assert "is on its way" in done.text
    mock_client.search_torrents.return_value = torrents({})
    empty = await mick.write("show me versions of get out 2017")
    assert "Add it when a good copy appears" in empty.buttons


async def test_following_from_there_keeps_the_options_of_a_followed_movie(
    mock_client, mick
) -> None:
    mock_client.list_watchlist.return_value = WatchlistResponse(
        items=[followed_movie(tmdb_id=GET_OUT)]
    )
    mock_client.search_torrents.return_value = torrents({})
    await mick.write("show me versions of get out 2017")
    await mick.press("Add it when a good copy appears")
    assert changes(mock_client) == []


async def test_a_movie_with_updates_only_can_be_downloaded_from_there(mock_client, mick) -> None:
    item = followed_movie(tmdb_id=GET_OUT)
    item.movie.paused = True
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    mock_client.search_torrents.return_value = torrents({})
    await mick.write("show me versions of get out 2017")
    await mick.press("Add it when a good copy appears")
    mock_client.resume_follow.assert_awaited_once_with(MediaType.MOVIE, GET_OUT)


@pytest.mark.parametrize(
    ("title", "is_offered"),
    [
        ({}, True),
        ({"marker": follow_marker(FollowLevel.UPDATES)}, True),
        ({"marker": follow_marker(FollowLevel.DOWNLOAD)}, False),
        ({"in_library": True}, False),
        ({"media_type": MediaType.SHOW}, False),
    ],
)
def test_waiting_is_offered_where_it_helps(title, is_offered) -> None:
    movie = Title(**{"media_type": MediaType.MOVIE, "tmdb_id": 1, "title": "Dune"} | title)
    assert DownloadActions._can_wait_for(movie) is is_offered


async def test_a_redo_that_finds_nothing_offers_no_follow(mock_client, mick) -> None:
    mock_client.search_torrents.return_value = torrents({})
    await mick.write("redo dune")
    assert "Add it when a good copy appears" not in mick.last.buttons


async def test_the_last_one_is_the_last_season(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    seasons = [o for o in (await mick.write("download the bear")).options if "eason" in o]
    assert seasons[-1].split()[1] in (await mick.write("the last one")).text
    assert "whole show" not in mick.last.text


async def test_a_job_knows_how_its_title_is_followed(mock_client) -> None:
    mock_client.title_detail.return_value = TitleDetail(
        media_type=MediaType.MOVIE,
        tmdb_id=DUNE,
        title="Dune",
        in_library=True,
        on_watchlist=True,
        follow_level=FollowLevel.UPDATES,
    )
    bare = Title(media_type=MediaType.MOVIE, tmdb_id=DUNE, title="Dune")
    known = await TitleActions._described(SimpleNamespace(_client=mock_client), bare)
    assert (known.in_library, known.marker) == (True, follow_marker(FollowLevel.UPDATES))


@pytest.mark.parametrize(
    ("kind", "country", "is_asked"),
    [(MediaType.SHOW, None, True), (MediaType.SHOW, "UK", False), (MediaType.MOVIE, None, False)],
)
async def test_the_card_of_a_show_says_when_its_name_is_shared(
    mock_client, kind, country, is_asked
) -> None:
    mock_client.title_detail.return_value = TitleDetail(
        media_type=kind, tmdb_id=1, title="The Office", year="2001", country="UK"
    )
    listed = Title(media_type=kind, tmdb_id=1, title="The Office", overview="x", country=country)
    known = await TitleActions._described(SimpleNamespace(_client=mock_client), listed)
    assert known.country == ("UK" if is_asked else country)
    assert mock_client.title_detail.await_count == is_asked


def test_what_needs_attention_keeps_its_country() -> None:
    item = AttentionItem(
        kind=AttentionKind.STUCK_DOWNLOAD,
        media_type=MediaType.SHOW,
        tmdb_id=1,
        title="The Office",
        year="2001",
        country="UK",
    )
    assert attention_title(item).name == "The Office (UK, 2001)"


@pytest.mark.parametrize("title", ["\u6c99\u4e18" * 150, "Dune " * 100])
def test_a_showtimes_address_fits_a_button(title) -> None:
    assert len(showtimes_url(title)) <= 512


async def test_the_page_name_works_as_the_list(mock_client, mick) -> None:
    asked = await mick.write("remove the bear from following")
    assert "Stop adding new episodes of **The Bear (2022)**?" in asked.text


async def test_the_download_step_of_a_show_offers_new_episodes(mock_client, mick) -> None:
    _nothing_listed(mock_client)
    await mick.write("download the bear")
    await mick.pick("New episodes from now on")
    assert changes(mock_client) == []
    await mick.press("Add to Library")
    assert mock_client.follow.await_args.args[2].start.mode is FollowStartMode.NEW_ONLY


async def test_a_stopped_movie_can_be_retried(mock_client, mick) -> None:
    movie = MovieFollowState(followed_at=NOW, stage=MovieStage.STOPPED)
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[followed_movie(movie=movie)])
    await mick.write("my watchlist")
    await mick.write("1")
    await mick.press("Retry")
    mock_client.retry_movie.assert_awaited_once()


async def test_episodes_and_what_is_missing(mick) -> None:
    await mick.write("episodes of the bear")
    assert "Season 1: 1 of 2 ready to watch" in mick.last.text
    assert "Season 1: 2" in (await mick.press("What is missing")).text
    inside = await mick.pick("Season 1")
    assert "**2. Hands** - missing" in inside.text
    assert "season 1, episode 2" in (await mick.pick("Hands")).text


async def test_a_movie_has_no_episodes(mick) -> None:
    assert "is a movie" in (await mick.write("episodes of dune 2021")).text


async def test_a_followed_episode_can_be_looked_for_again(mock_client, mick) -> None:
    listed = episodes()
    listed[1].submitted = SubmissionState.SUBMITTED
    followed = show(episodes=listed, watchlist_kind=WatchlistKind.FOLLOWING)
    mock_client.browse_show.return_value = mock_client.watchlist_episodes.return_value = followed
    await mick.write("episodes of the bear season 1")
    await mick.pick("Hands")
    await mick.press("Look for it again")
    mock_client.retry_episode.assert_awaited_once_with(BEAR, 1, 2)


async def test_an_unknown_season(mick) -> None:
    assert "There is no" in (await mick.write("episodes of the bear season 9")).text


# --- jobs ---


async def test_how_a_download_stands(mock_client, mick) -> None:
    assert "DONE" in (await mick.write("is dune done")).text
    mock_client.list_jobs.return_value = JobsResponse(status="success", jobs=[])
    assert "Ready to watch" in (await mick.write("is dune done")).text
    assert "no download of **heat**" in (await mick.write("is heat done")).text


async def test_retry_and_dismiss_ask(mock_client, mick) -> None:
    assert "stalled" in (await mick.write("retry heat")).text
    assert changes(mock_client) == []
    await mick.press("Retry")
    mock_client.retry_job.assert_awaited_once_with("job-2")
    await mick.write("dismiss heat")
    await mick.press("Dismiss")
    mock_client.dismiss_job.assert_awaited_once_with("job-2")
    assert "is stuck" in (await mick.write("retry dune")).text


async def test_redo_replaces_a_finished_download(mock_client, mick) -> None:
    listed = await mick.write("redo dune")
    assert "replaces the original download" in listed.text
    asked = await mick.pick("4K")
    assert "replaces the download of Dune (2021)" in asked.text
    assert changes(mock_client) == []
    await mick.press("Replace")
    assert mock_client.redo.await_args.args[0] == "job-1"
    assert mock_client.download.await_count == 0


async def test_a_vanished_torrent_offers_redo_instead_of_retry(mock_client, mick) -> None:
    gone = job(status="NEEDS_ATTENTION", attention_cause="TORRENT_GONE")
    mock_client.list_jobs.return_value = JobsResponse(status="success", jobs=[gone])
    await mick.write("what failed")
    assert (await mick.write("1")).buttons == ["Redo", "Dismiss", "Title"]


async def test_what_may_be_another_show_is_not_retried(mock_client, mick) -> None:
    held = job(status="NEEDS_ATTENTION", attention_cause="MAY_BE_WRONG")
    mock_client.list_jobs.return_value = JobsResponse(status="success", jobs=[held])
    await mick.write("what failed")
    assert (await mick.write("1")).buttons == ["Dismiss", "Title"]


# --- library ---


async def test_do_i_have_it(mick) -> None:
    assert "8.0 GB" in (await mick.write("do i have dune")).text
    answer = await mick.write("do i have heat")
    assert "not in the library" in answer.text


async def test_what_is_in_the_library(mick) -> None:
    listed = await mick.write("what movies do i have")
    assert "Movies in the library: 1, 8.0 GB" in listed.text
    assert listed.options == ["Dune (2021)"]


async def test_delete_shows_the_plan_first(mock_client, mick) -> None:
    plan = await mick.write("delete dune")
    assert "Dune (2021).mkv" in plan.text and "8.0 GB" in plan.text
    assert "cannot be undone" in plan.text
    assert changes(mock_client) == []
    done = await mick.press("Delete")
    request = mock_client.delete_from_library.await_args.args[0]
    assert (request.fingerprint, request.stop_following) == ("f1", False)
    assert "8.0 GB free again" in done.text


async def test_keeping_it_deletes_nothing(mock_client, mick) -> None:
    await mick.write("delete dune")
    assert (await mick.press("Keep it")).content == "Nothing was deleted."
    assert changes(mock_client) == []


async def test_delete_a_season(mock_client, mick) -> None:
    plan = await mick.write("delete the bear season 1")
    assert "The Bear, season 1" in plan.text
    assert mock_client.library_deletion_plan.await_args.args[0].season == 1


async def test_delete_it_means_the_season_talked_about(mock_client, mick) -> None:
    await mick.write("the bear season 2")
    await mick.write("delete it")
    assert mock_client.library_deletion_plan.await_args.args[0].season == 2


async def test_delete_a_show_asks_what_of_it(mock_client, mick) -> None:
    asked = await mick.write("delete the bear")
    assert asked.options == ["The whole show", "Season 1", "Season 2"]
    await mick.write("the first one")
    await mick.press("Delete, and stop adding new episodes")
    assert mock_client.delete_from_library.await_args.args[0].stop_following


async def test_a_refused_or_unanswered_delete(mock_client, mick) -> None:
    mock_client.delete_from_library.return_value = _refusal("PLAN_CHANGED", "It changed.")
    await mick.write("delete dune")
    assert (await mick.press("Delete")).content == "It changed."
    mock_client.delete_from_library.return_value = None
    await mick.write("delete dune")
    assert "not certain" in (await mick.press("Delete")).text


async def test_a_title_jellyfin_did_not_match(mock_client, mick) -> None:
    home_video = library_titles()[0].model_copy(update={"tmdb_id": None, "title": "Birthday"})
    mock_client.list_library.return_value.titles = [home_video]
    await mick.write("library")
    assert (await mick.write("1")).buttons == ["Delete..."]
    mock_client.library_deletion_plan.reset_mock()
    await mick.write("delete it")
    mock_client.library_deletion_plan.assert_awaited_once()


# --- the rest ---


async def test_storage_seeding_and_messages(mock_client, mick) -> None:
    assert "1200.0 GB" in (await mick.write("how much space is left")).text
    await mick.write("stop seeding")
    assert changes(mock_client) == []
    assert "Stopped 2 torrents." in (await mick.press("Stop seeding")).text
    assert "Messages are on" in (await mick.write("messages on")).text
    mock_client.turn_notices_on.assert_awaited_once_with(1)
    assert "Messages are off" in (await mick.write("messages off")).text


async def test_the_link_to_the_web_page(mock_client, mick) -> None:
    answer = await mick.write("what's the link to the web ui?")
    assert "http://192.0.2.7:8081" in answer.text and "at home" in answer.text
    mock_client.get_settings.return_value = web_address("192.0.2.7:8081")
    assert "http://192.0.2.7:8081" in (await mick.write("link")).text
    for unusable in ("", "javascript:alert(1)", "on the fridge"):
        mock_client.get_settings.return_value = web_address(unusable)
        assert "is not set" in (await mick.write("link")).text


async def test_help_and_menu(mick) -> None:
    assert (await mick.write("help")).content == HELP_TEXT
    for text in ("menu", "hi", "", "/search dune"):
        assert (await mick.write(text)).content == MENU_TEXT


async def test_small_talk_never_repeats_itself(mick) -> None:
    said = [(await mick.write("tell me a joke")).content for _ in range(10)]
    assert all(a != b for a, b in zip(said, said[1:], strict=False))
    assert "Press the button" in (await mick.write("yes")).text


async def test_a_gateway_that_is_away(mock_client, mick) -> None:
    for name in ("list_jobs", "list_library", "list_watchlist", "get_transfers", "get_storage"):
        getattr(mock_client, name).return_value = None
    for text in ("jobs", "library", "my watchlist", "downloads", "storage", "delete dune"):
        assert (await mick.write(text)).content == NO_ANSWER_MESSAGE, text


async def test_a_surprise_is_answered_too(mock_client, mick) -> None:
    mock_client.get_storage.side_effect = RuntimeError("boom")
    with pytest.raises(AssertionError, match="see the log"):
        await mick.write("storage")


async def test_the_log_counts_and_never_quotes(mock_client, mock_config, caplog) -> None:
    today = [date(2026, 12, 1)]
    mick = Person(mock_client, mock_config, tally=Tally(today=lambda: today[0]))
    for text in ("dune", "storage", "thanks", "xyzzy"):
        await mick.write(text)
    today[0] = date(2026, 12, 2)
    with caplog.at_level(logging.INFO):
        mick.tally.note(Kind.TALK)
    assert "2026-12-01: 1 commands, 1 titles, 1 small talk, 1 not understood" in caplog.text
    assert "xyzzy" not in caplog.text


# --- a chain that is broken off ---


async def test_another_title_in_the_middle_starts_over(mock_client, mick) -> None:
    asked = await mick.write("download the bear")
    assert asked.options[:2] == ["Season 1", "Season 2"]
    assert "Get Out (2017)" in (await mick.write("get out")).text
    assert "Add **Get Out (2017)**" in (await mick.write("download it")).text
    assert changes(mock_client) == []


async def test_an_old_button_keeps_its_own_title(mock_client, mick) -> None:
    old = await mick.write("download dune 2021")
    await mick.write("get out")
    await mick.press("Add to Library", on=old)
    assert mock_client.download_best.await_args.args[0].tmdb_id == DUNE


async def test_a_new_list_replaces_the_old_one(mick) -> None:
    await mick.write("dune")
    await mick.write("the bear")
    assert "The Bear (2022)" in (await mick.write("the first one")).text


async def test_a_season_does_not_stick_to_the_next_title(mick) -> None:
    await mick.write("the bear season 2")
    await mick.write("dune 2021")
    asked = await mick.write("download it")
    assert "Dune (2021)" in asked.text and "season" not in asked.text


async def test_small_talk_does_not_lose_the_thread(mick) -> None:
    await mick.write("dune 2021")
    await mick.write("thanks")
    assert "Dune (2021)" in (await mick.write("download it")).text
