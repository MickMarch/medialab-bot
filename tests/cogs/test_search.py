from unittest.mock import AsyncMock

import pytest
from medialab_contracts import ExistingCopy, MediaType, PosterSize, WatchlistKind, poster_url

from medialab_bot.cogs.search import SearchCog
from medialab_bot.constants import AUTO_MARKER, IN_LIBRARY_MARKER, PAUSED_MARKER
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.jobs import JobView
from medialab_bot.schemas.tmdb import TmdbSearchResponse, TmdbSearchResult
from medialab_bot.schemas.torrents import TorrentResult, TorrentSearchResponse
from medialab_bot.views.tmdb import TmdbSelectMenu
from medialab_bot.views.torrent import TorrentSelectMenu
from tests.helpers import make_interaction

_JOB = JobView(
    id="job-abc",
    torrent_hash="abc123",
    release_name="Dune.2021.1080p",
    media_type=MediaType.MOVIE,
    tmdb_id=438631,
    status="DOWNLOAD_SUBMITTED",
    created_at="2026-06-26T00:00:00+00:00",
    updated_at="2026-06-26T00:00:00+00:00",
)


def _make_tmdb_result(
    tmdb_id: int = 1,
    title: str = "Test Movie",
    year: str = "2024",
    media_type: str = "movie",
    on_watchlist: bool = False,
    watchlist_kind: WatchlistKind | None = None,
    in_library: bool = False,
) -> TmdbSearchResult:
    return TmdbSearchResult(
        tmdb_id=tmdb_id,
        title=title,
        year=year,
        media_type=media_type,
        overview="Overview.",
        vote_average=7.0,
        poster_path=None,
        on_watchlist=on_watchlist,
        watchlist_kind=watchlist_kind,
        in_library=in_library,
    )


def _make_tmdb_response(results: list[TmdbSearchResult]) -> TmdbSearchResponse:
    return TmdbSearchResponse(status="success", message="", data=results)


def _make_torrent_result(
    filename: str = "Dune.2021.1080p.mkv",
    magnet: str = "magnet:?xt=urn:btih:abc",
    seeders: int = 100,
    languages: list[str] | None = None,
    multi_audio: bool = False,
) -> TorrentResult:
    return TorrentResult(
        file_name=filename,
        file_url=magnet,
        seeders=seeders,
        leechers=5,
        file_size=8_000_000_000,
        languages=languages or [],
        multi_audio=multi_audio,
    )


def _make_torrent_response(groups: dict[str, list[TorrentResult]]) -> TorrentSearchResponse:
    return TorrentSearchResponse(status="success", message="", data=groups)


def _tmdb_view(results, client, mock_config) -> TmdbSelectMenu:
    return TmdbSelectMenu(
        results,
        client,
        max_results=mock_config.select_max_results,
        results_per_resolution=mock_config.torrent_results_per_resolution,
    )


def _torrent_view(
    groups, client, mock_config, media_type=MediaType.MOVIE, tmdb_id=438631
) -> TorrentSelectMenu:
    return TorrentSelectMenu(
        groups,
        client,
        results_per_resolution=mock_config.torrent_results_per_resolution,
        media_type=media_type,
        tmdb_id=tmdb_id,
    )


# --- /search command ---


@pytest.mark.asyncio
async def test_search_defers_before_api_call(mock_client, mock_config):
    mock_client.search_tmdb = AsyncMock(return_value=_make_tmdb_response([_make_tmdb_result()]))
    cog = SearchCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.search.callback(cog, interaction, query="dune")

    interaction.response.defer.assert_awaited_once()


@pytest.mark.asyncio
async def test_search_sends_searching_message_then_edits_with_view(mock_client, mock_config):
    mock_client.search_tmdb = AsyncMock(return_value=_make_tmdb_response([_make_tmdb_result()]))
    cog = SearchCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.search.callback(cog, interaction, query="dune")

    mock_client.search_tmdb.assert_awaited_once_with("dune")
    interaction.followup.send.assert_awaited_once()
    message = interaction.followup.send.return_value
    message.edit.assert_awaited_once()
    assert message.edit.call_args.kwargs.get("view") is not None


@pytest.mark.asyncio
async def test_search_edits_message_with_error_on_empty_results(mock_client, mock_config):
    mock_client.search_tmdb = AsyncMock(return_value=_make_tmdb_response([]))
    cog = SearchCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.search.callback(cog, interaction, query="xyzzy")

    message = interaction.followup.send.return_value
    message.edit.assert_awaited_once()


@pytest.mark.asyncio
async def test_search_edits_message_with_error_on_client_none(mock_client, mock_config):
    mock_client.search_tmdb = AsyncMock(return_value=None)
    cog = SearchCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.search.callback(cog, interaction, query="dune")

    message = interaction.followup.send.return_value
    message.edit.assert_awaited_once()


# --- TmdbSelectMenu ---


@pytest.mark.asyncio
async def test_tmdb_select_calls_torrent_search_with_title_and_year(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    mock_client.search_torrents.assert_awaited_once()
    args = mock_client.search_torrents.await_args.args
    assert args[0] == "Dune 2021"
    assert MediaType.MOVIE in args or (
        mock_client.search_torrents.await_args.kwargs.get("media_type") is MediaType.MOVIE
    )


@pytest.mark.asyncio
async def test_tmdb_select_defers_before_torrent_search(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    interaction.response.defer.assert_awaited_once()


@pytest.mark.asyncio
async def test_tmdb_select_sends_torrent_picker_on_results(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    last_edit = interaction.edit_original_response.call_args_list[-1]
    assert last_edit.kwargs.get("view") is not None


@pytest.mark.asyncio
async def test_tmdb_select_edits_message_with_error_on_no_torrents(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(return_value=_make_torrent_response({}))
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    interaction.edit_original_response.assert_awaited()


@pytest.mark.asyncio
async def test_tmdb_select_edits_message_with_error_on_client_none(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(return_value=None)
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    interaction.edit_original_response.assert_awaited()


@pytest.mark.asyncio
async def test_tmdb_select_handles_malformed_data(mock_client, mock_config):
    view = _tmdb_view([_make_tmdb_result(tmdb_id=42)], mock_client, mock_config)
    interaction = make_interaction()
    interaction.data = {}

    await view.select.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True


# --- TorrentSelectMenu ---


@pytest.mark.asyncio
async def test_torrent_select_calls_download_with_correct_magnet(mock_client, mock_config):
    groups = {
        "1080p": [
            _make_torrent_result(magnet="magnet:?xt=urn:btih:aaa", seeders=200),
            _make_torrent_result(magnet="magnet:?xt=urn:btih:bbb", seeders=100),
        ],
        "720p": [
            _make_torrent_result(magnet="magnet:?xt=urn:btih:ccc", seeders=50),
        ],
    }
    mock_client.download = AsyncMock(return_value=DownloadResponse(status="success", job=_JOB))
    view = _torrent_view(groups, mock_client, mock_config, media_type=MediaType.MOVIE, tmdb_id=42)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:1"]})

    await view.select.callback(interaction)

    args = mock_client.download.await_args.args
    assert args[:3] == ("magnet:?xt=urn:btih:bbb", MediaType.MOVIE, 42)
    assert isinstance(args[3], str) and args[3]
    # A movie has no scope; the gateway treats absent season/episode as none.
    kwargs = mock_client.download.await_args.kwargs
    assert kwargs.get("season") is None
    assert kwargs.get("episode") is None


@pytest.mark.asyncio
async def test_torrent_select_options_sorted_descending_by_seeders(mock_client, mock_config):
    groups = {
        "1080p": [
            _make_torrent_result(filename="low.mkv", seeders=10),
            _make_torrent_result(filename="high.mkv", seeders=500),
            _make_torrent_result(filename="mid.mkv", seeders=200),
        ],
    }
    view = _torrent_view(groups, mock_client, mock_config)
    indexed = [view._indexed[o.value] for o in view.select.options]
    seeders = [r.seeders for r in indexed]
    assert seeders == sorted(seeders, reverse=True)


def test_torrent_select_option_description_shows_seeders_and_size(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(seeders=123)]}  # file_size 8_000_000_000
    view = _torrent_view(groups, mock_client, mock_config)
    assert view.select.options[0].description == "123 seeders · 8.0 GB"


@pytest.mark.asyncio
async def test_torrent_select_caps_at_configured_limit(mock_client, mock_config):
    mock_config.torrent_results_per_resolution = 3
    groups = {
        "1080p": [_make_torrent_result(seeders=i) for i in range(10)],
    }
    view = _torrent_view(groups, mock_client, mock_config)
    assert len(view.select.options) <= 3


@pytest.mark.asyncio
async def test_torrent_select_groups_all_resolutions(mock_client, mock_config):
    groups = {
        "1080p": [_make_torrent_result(seeders=100)],
        "720p": [_make_torrent_result(seeders=50)],
        "480p": [_make_torrent_result(seeders=20)],
    }
    view = _torrent_view(groups, mock_client, mock_config)
    labels = [o.label for o in view.select.options]
    assert any("1080p" in lbl for lbl in labels)
    assert any("720p" in lbl for lbl in labels)
    assert any("480p" in lbl for lbl in labels)


@pytest.mark.asyncio
async def test_torrent_select_sends_ephemeral_confirm_on_success(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(return_value=DownloadResponse(status="success", job=_JOB))
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    interaction.response.defer.assert_awaited_once()
    interaction.followup.send.assert_awaited_once()
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True


@pytest.mark.asyncio
async def test_torrent_select_sends_ephemeral_error_on_download_failure(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(return_value=None)
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    interaction.response.defer.assert_awaited_once()
    interaction.followup.send.assert_awaited_once()
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True


@pytest.mark.asyncio
async def test_torrent_select_handles_malformed_value(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result()]}
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["bad-value"]})

    await view.select.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True


# --- state threading: tmdb_id + media_type flow TMDB pick -> torrent pick ---


@pytest.mark.asyncio
async def test_tmdb_select_show_opens_season_scope_picker(mock_client, mock_config):
    from medialab_bot.schemas.tmdb import TmdbMediaDetailResponse
    from medialab_bot.views.scope import SeasonScopeSelectMenu

    result = _make_tmdb_result(tmdb_id=1396, title="Breaking Bad", year="2008", media_type="tv")
    mock_client.search_tmdb_show = AsyncMock(
        return_value=TmdbMediaDetailResponse(
            status="success",
            message="",
            data={
                "seasons": [
                    {"season_number": 1, "name": "Season 1", "episode_count": 7},
                    {"season_number": 2, "name": "Season 2", "episode_count": 13},
                ]
            },
        )
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1396:tv"]})

    await view.select.callback(interaction)

    # A show pick fetches season detail and opens the scope picker - no immediate
    # torrent search (the user still has to pick a season/episode scope).
    mock_client.search_tmdb_show.assert_awaited_once_with(1396)
    mock_client.search_torrents.assert_not_called()
    forwarded = interaction.edit_original_response.call_args_list[-1].kwargs["view"]
    assert isinstance(forwarded, SeasonScopeSelectMenu)


@pytest.mark.asyncio
async def test_tmdb_select_movie_threads_into_torrent_view(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021", media_type="movie")
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    forwarded = interaction.edit_original_response.call_args_list[-1].kwargs["view"]
    assert isinstance(forwarded, TorrentSelectMenu)
    assert forwarded._media_type is MediaType.MOVIE
    assert forwarded._tmdb_id == 42


@pytest.mark.asyncio
async def test_tmdb_select_rejects_unmappable_media_type(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=5, title="Some Person", media_type="person")
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["5:person"]})

    await view.select.callback(interaction)

    interaction.response.send_message.assert_awaited_once()
    mock_client.search_torrents.assert_not_called()


@pytest.mark.parametrize(
    ("languages", "multi", "suffix"),
    [
        ([], False, ""),
        (["French"], False, " · FRENCH"),
        (["Italian", "English"], False, " · ITALIAN/ENGLISH"),
        (["French"], True, " · FRENCH · MULTi"),
        ([], True, " · MULTi"),
    ],
)
def test_torrent_select_option_description_shows_language_tags(
    mock_client, mock_config, languages, multi, suffix
):
    groups = {"1080p": [_make_torrent_result(seeders=7, languages=languages, multi_audio=multi)]}
    view = _torrent_view(groups, mock_client, mock_config)
    assert view.select.options[0].description == "7 seeders · 8.0 GB" + suffix


async def test_typed_query_is_sent_as_alt_query(mock_client, mock_config):
    from medialab_bot.schemas.torrents import TorrentSearchResponse

    mock_client.search_torrents = AsyncMock(
        return_value=TorrentSearchResponse(status="success", message="", data={})
    )
    view = TmdbSelectMenu(
        [
            _make_tmdb_result(
                tmdb_id=1, title="Lee Cronin's The Mummy", year="2026", media_type="movie"
            )
        ],
        mock_client,
        max_results=25,
        results_per_resolution=5,
        typed_query="the mummy",
    )
    interaction = make_interaction()
    interaction.data = {"values": ["1:movie"]}
    await view._on_select(interaction)
    mock_client.search_torrents.assert_awaited_once_with(
        "Lee Cronin's The Mummy 2026",
        MediaType.MOVIE,
        season=None,
        episode=None,
        alt_query="the mummy 2026",
    )


def _embeds_sent(interaction) -> list:
    return [
        c.kwargs["embed"]
        for c in interaction.edit_original_response.call_args_list
        if c.kwargs.get("embed") is not None
    ]


@pytest.mark.asyncio
async def test_tmdb_select_shows_poster_thumbnail(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021").model_copy(
        update={"poster_path": "/dune.jpg"}
    )
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    embeds = _embeds_sent(interaction)
    assert embeds
    assert embeds[0].thumbnail.url == poster_url("/dune.jpg", PosterSize.THUMBNAIL)
    assert embeds[0].title == "Dune (2021)"


@pytest.mark.asyncio
async def test_tmdb_select_without_poster_has_no_thumbnail(mock_client, mock_config):
    result = _make_tmdb_result(tmdb_id=42, title="Dune", year="2021")
    mock_client.search_torrents = AsyncMock(
        return_value=_make_torrent_response({"1080p": [_make_torrent_result()]})
    )
    view = _tmdb_view([result], mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["42:movie"]})

    await view.select.callback(interaction)

    embeds = _embeds_sent(interaction)
    assert embeds
    assert embeds[0].thumbnail.url is None


def test_tmdb_select_description_marks_watchlist_kind_and_in_library(mock_client, mock_config):
    results = [
        _make_tmdb_result(1, "Plain"),
        _make_tmdb_result(2, "Kept", on_watchlist=True, watchlist_kind=WatchlistKind.SAVED),
        _make_tmdb_result(3, "Owned", in_library=True),
        _make_tmdb_result(
            4, "Tracked", media_type="tv", on_watchlist=True, watchlist_kind=WatchlistKind.FOLLOWING
        ),
    ]
    plain, kept, owned, tracked = (
        o.description or "" for o in _tmdb_view(results, mock_client, mock_config).select.options
    )
    assert PAUSED_MARKER not in plain
    assert IN_LIBRARY_MARKER not in plain
    assert PAUSED_MARKER in kept
    assert IN_LIBRARY_MARKER not in kept
    assert IN_LIBRARY_MARKER in owned
    assert PAUSED_MARKER not in owned
    assert AUTO_MARKER in tracked
    assert PAUSED_MARKER not in tracked


def test_tmdb_select_description_falls_back_to_saved_without_kind(mock_client, mock_config):
    results = [_make_tmdb_result(1, "Kept", on_watchlist=True)]
    (kept,) = (
        o.description or "" for o in _tmdb_view(results, mock_client, mock_config).select.options
    )
    assert PAUSED_MARKER in kept


def test_tmdb_result_markers_default_false():
    result = TmdbSearchResult.model_validate(
        {
            "tmdb_id": 1,
            "title": "T",
            "year": "2024",
            "media_type": "movie",
            "overview": "",
            "vote_average": 1.0,
            "poster_path": None,
        }
    )
    assert result.on_watchlist is False
    assert result.watchlist_kind is None
    assert result.in_library is False


@pytest.mark.asyncio
async def test_torrent_select_explains_a_failed_download_when_vpn_is_not_bound(
    mock_client, mock_config
):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(return_value=None)
    health = mock_client.health.return_value
    mock_client.health = AsyncMock(
        return_value=health.model_copy(update={"vpn_interface_bound": False})
    )
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    message = interaction.followup.send.call_args.args[0]
    assert "VPN" in message
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True


@pytest.mark.asyncio
async def test_torrent_select_shows_the_detail_for_a_retryable_code(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(
        return_value=GatewayError(
            status_code=503,
            code="SOURCE_UNREACHABLE",
            detail="The source page could not be reached; the request can be retried.",
        )
    )
    mock_client.health = AsyncMock()
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    message = interaction.followup.send.call_args.args[0]
    assert "could not be reached" in message
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True
    mock_client.health.assert_not_awaited()


@pytest.mark.asyncio
async def test_torrent_select_keeps_the_generic_error_for_an_unknown_code(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(
        return_value=GatewayError(status_code=500, code="INTERNAL_ERROR", detail="/srv/secret")
    )
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    message = interaction.followup.send.call_args.args[0]
    assert "/srv/secret" not in message
    assert "try again" in message.lower()


@pytest.mark.asyncio
async def test_torrent_select_keeps_the_generic_error_when_vpn_is_bound(mock_client, mock_config):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    mock_client.download = AsyncMock(return_value=None)
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    message = interaction.followup.send.call_args.args[0]
    assert "VPN" not in message
    assert "try again" in message.lower()


# --- the movie is in the library already ---


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("button", "answer"), [("keep", ExistingCopy.KEEP), ("replace", ExistingCopy.REPLACE)]
)
async def test_a_copy_in_the_library_asks_then_downloads(mock_client, mock_config, button, answer):
    groups = {"1080p": [_make_torrent_result(magnet="magnet:?xt=urn:btih:abc")]}
    refusal = GatewayError(status_code=409, code="COPY_IN_LIBRARY", detail="Dune is there: 720p.")
    mock_client.download = AsyncMock(
        side_effect=[refusal, DownloadResponse(status="success", job=_JOB)]
    )
    view = _torrent_view(groups, mock_client, mock_config)
    interaction = make_interaction()
    interaction.configure_mock(data={"values": ["1080p:0"]})

    await view.select.callback(interaction)

    assert interaction.followup.send.await_args.args[0] == refusal.detail
    choice = interaction.followup.send.await_args.kwargs["view"]
    assert mock_client.download.await_args.kwargs["existing"] is ExistingCopy.ASK

    pressed = make_interaction()
    await getattr(choice, button).callback(pressed)

    assert mock_client.download.await_args.kwargs["existing"] is answer
    assert choice.is_finished()
    pressed.response.edit_message.assert_awaited_once_with(view=None)
    assert "Download started" in pressed.followup.send.await_args.args[0]
