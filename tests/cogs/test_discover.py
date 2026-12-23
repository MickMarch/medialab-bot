import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from discord import app_commands
from medialab_contracts import (
    DEFAULT_FOLLOW_RESOLUTION,
    DiscoverItem,
    DiscoverResponse,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    FollowState,
    Genre,
    GenresResponse,
    MediaType,
    MovieFollowRequest,
    MovieFollowState,
    PosterSize,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistKind,
    WatchlistResponse,
    poster_url,
)

from medialab_bot.cogs.discover import DiscoverCog
from medialab_bot.constants import (
    AUTO_MARKER,
    DISCORD_AUTOCOMPLETE_MAX_CHOICES,
    PAUSED_MARKER,
)
from medialab_bot.views.discover import (
    FOLLOW_LABEL,
    UNFOLLOW_LABEL,
    TitleActionView,
    TitlePickView,
)
from tests.helpers import make_interaction

_NOW = datetime(2026, 9, 27, tzinfo=UTC)
_POSTER = "/dune.jpg"
_MOVIE = app_commands.Choice(name="Movie", value=MediaType.MOVIE.value)
_SHOW = app_commands.Choice(name="Show", value=MediaType.SHOW.value)
_NEW_ONLY_FOLLOW = FollowRequest(
    start=FollowStart(mode=FollowStartMode.NEW_ONLY), resolution=DEFAULT_FOLLOW_RESOLUTION
)


def _item(
    tmdb_id: int = 1,
    title: str = "Dune",
    media_type: MediaType = MediaType.MOVIE,
    poster_path: str | None = _POSTER,
    in_library: bool = False,
    on_watchlist: bool = False,
    watchlist_kind: WatchlistKind | None = None,
) -> DiscoverItem:
    return DiscoverItem(
        tmdb_id=tmdb_id,
        media_type=media_type,
        title=title,
        year="2021",
        overview="Sand.",
        vote_average=7.8,
        poster_path=poster_path,
        in_library=in_library,
        on_watchlist=on_watchlist,
        watchlist_kind=watchlist_kind,
    )


def _saved(tmdb_id: int = 1, media_type: MediaType = MediaType.MOVIE) -> WatchlistItem:
    return WatchlistItem(
        tmdb_id=tmdb_id,
        media_type=media_type,
        title="Dune",
        year="2021",
        poster_path=_POSTER,
        overview="Sand.",
        added_at=_NOW,
    )


def _followed(tmdb_id: int = 1, last_submitted: str | None = None) -> WatchlistItem:
    return WatchlistItem(
        tmdb_id=tmdb_id,
        media_type=MediaType.SHOW,
        kind=WatchlistKind.FOLLOWING,
        title="Dune",
        year="2021",
        poster_path=_POSTER,
        overview="Sand.",
        added_at=_NOW,
        follow=FollowState(
            start=FollowStart(mode=FollowStartMode.NEW_ONLY),
            followed_at=_NOW,
            last_submitted=last_submitted,
        ),
    )


def _movie(tmdb_id: int = 1, paused: bool = False) -> WatchlistItem:
    state = MovieFollowState(followed_at=_NOW, paused=paused)
    return _saved(tmdb_id).model_copy(update={"kind": WatchlistKind.FOLLOWING, "movie": state})


def _discover(items: list[DiscoverItem]) -> DiscoverResponse:
    return DiscoverResponse(items=items, page=1, total_pages=1, cached_at=_NOW)


def _sent_kwargs(interaction) -> dict:
    return interaction.followup.send.call_args.kwargs


# --- /popular ---


@pytest.mark.asyncio
async def test_popular_passes_type_and_genre_to_client(mock_client, mock_config):
    mock_client.discover = AsyncMock(return_value=_discover([_item()]))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_SHOW, genre=18)

    interaction.response.defer.assert_awaited_once()
    assert interaction.response.defer.call_args.kwargs.get("ephemeral") is True
    mock_client.discover.assert_awaited_once_with(MediaType.SHOW, genre=18)


@pytest.mark.asyncio
async def test_popular_without_genre_passes_none(mock_client, mock_config):
    mock_client.discover = AsyncMock(return_value=_discover([_item()]))
    cog = DiscoverCog(mock_client, mock_config)

    await cog.popular.callback(cog, make_interaction(), media_type=_MOVIE, genre=None)

    mock_client.discover.assert_awaited_once_with(MediaType.MOVIE, genre=None)


@pytest.mark.asyncio
async def test_popular_lists_titles_with_rating_and_library_marker(mock_client, mock_config):
    items = [_item(1, "Dune", in_library=True), _item(2, "Arrival")]
    mock_client.discover = AsyncMock(return_value=_discover(items))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    kwargs = _sent_kwargs(interaction)
    assert kwargs["ephemeral"] is True
    assert isinstance(kwargs["view"], TitlePickView)
    lines = kwargs["embed"].description.splitlines()
    assert lines[0].startswith("Dune (2021) - 7.8")
    assert "in Jellyfin" in lines[0]
    assert "in Jellyfin" not in lines[1]


@pytest.mark.asyncio
async def test_popular_marks_listed_titles(mock_client, mock_config):
    items = [
        _item(1, "Dune", on_watchlist=True, watchlist_kind=WatchlistKind.SAVED),
        _item(2, "Arrival"),
        _item(
            3,
            "Severance",
            media_type=MediaType.SHOW,
            on_watchlist=True,
            watchlist_kind=WatchlistKind.FOLLOWING,
        ),
    ]
    mock_client.discover = AsyncMock(return_value=_discover(items))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    kwargs = _sent_kwargs(interaction)
    lines = kwargs["embed"].description.splitlines()
    assert PAUSED_MARKER in lines[0]
    assert PAUSED_MARKER not in lines[1]
    assert AUTO_MARKER in lines[2]
    assert PAUSED_MARKER not in lines[2]
    options = kwargs["view"].select.options
    assert PAUSED_MARKER in (options[0].description or "")
    assert PAUSED_MARKER not in (options[1].description or "")
    assert AUTO_MARKER in (options[2].description or "")


@pytest.mark.asyncio
async def test_popular_marks_listed_title_without_kind_as_paused(mock_client, mock_config):
    mock_client.discover = AsyncMock(return_value=_discover([_item(1, on_watchlist=True)]))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    assert PAUSED_MARKER in _sent_kwargs(interaction)["embed"].description


@pytest.mark.asyncio
async def test_popular_caps_at_select_max_results(mock_client, mock_config):
    mock_config.select_max_results = 3
    items = [_item(i, f"T{i}") for i in range(10)]
    mock_client.discover = AsyncMock(return_value=_discover(items))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    kwargs = _sent_kwargs(interaction)
    assert len(kwargs["view"].select.options) == 3
    assert len(kwargs["embed"].description.splitlines()) == 3


@pytest.mark.asyncio
async def test_popular_tmdb_unavailable_shows_friendly_message(mock_client, mock_config):
    mock_client.discover = AsyncMock(return_value=None)
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    kwargs = _sent_kwargs(interaction)
    assert kwargs["ephemeral"] is True
    assert "view" not in kwargs
    assert "try again" in interaction.followup.send.call_args.args[0].lower()


@pytest.mark.asyncio
async def test_popular_empty_list_says_so(mock_client, mock_config):
    mock_client.discover = AsyncMock(return_value=_discover([]))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.popular.callback(cog, interaction, media_type=_MOVIE, genre=None)

    assert "view" not in _sent_kwargs(interaction)


# --- genre autocomplete ---


def _genres(*names: str) -> GenresResponse:
    return GenresResponse(genres=[Genre(id=i, name=n) for i, n in enumerate(names)])


@pytest.mark.asyncio
async def test_genre_autocomplete_filters_by_typed_text(mock_client, mock_config):
    mock_client.discover_genres = AsyncMock(return_value=_genres("Action", "Drama", "Adventure"))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()
    interaction.namespace = SimpleNamespace(type=MediaType.SHOW.value)

    choices = await cog.genre_autocomplete(interaction, "ac")

    mock_client.discover_genres.assert_awaited_once_with(MediaType.SHOW)
    assert [c.name for c in choices] == ["Action"]
    assert choices[0].value == 0


@pytest.mark.asyncio
async def test_genre_autocomplete_is_case_insensitive_substring(mock_client, mock_config):
    mock_client.discover_genres = AsyncMock(return_value=_genres("Action", "Drama", "Adventure"))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()
    interaction.namespace = SimpleNamespace(type=MediaType.MOVIE.value)

    choices = await cog.genre_autocomplete(interaction, "A")

    assert [c.name for c in choices] == ["Action", "Drama", "Adventure"]


@pytest.mark.asyncio
async def test_genre_autocomplete_defaults_to_movie(mock_client, mock_config):
    mock_client.discover_genres = AsyncMock(return_value=_genres("Action"))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()
    interaction.namespace = SimpleNamespace()

    await cog.genre_autocomplete(interaction, "")

    mock_client.discover_genres.assert_awaited_once_with(MediaType.MOVIE)


@pytest.mark.asyncio
async def test_genre_autocomplete_caps_at_discord_limit(mock_client, mock_config):
    names = [f"Genre {i}" for i in range(DISCORD_AUTOCOMPLETE_MAX_CHOICES + 10)]
    mock_client.discover_genres = AsyncMock(return_value=_genres(*names))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()
    interaction.namespace = SimpleNamespace(type=MediaType.MOVIE.value)

    choices = await cog.genre_autocomplete(interaction, "genre")

    assert len(choices) == DISCORD_AUTOCOMPLETE_MAX_CHOICES


@pytest.mark.asyncio
async def test_genre_autocomplete_empty_when_client_fails(mock_client, mock_config):
    mock_client.discover_genres = AsyncMock(return_value=None)
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()
    interaction.namespace = SimpleNamespace(type=MediaType.MOVIE.value)

    assert await cog.genre_autocomplete(interaction, "a") == []


# --- picking a title ---


def _pick_view(mock_client, items) -> TitlePickView:
    return TitlePickView(items, mock_client, max_results=25, results_per_resolution=5)


async def _pick_first(mock_client, item) -> TitleActionView:
    view = _pick_view(mock_client, [item])
    interaction = make_interaction()
    interaction.data = {"values": [view.select.options[0].value]}
    await view._on_select(interaction)
    return _sent_kwargs(interaction)["view"]


@pytest.mark.asyncio
@pytest.mark.parametrize("media_type", list(MediaType))
async def test_select_shows_download_and_auto_download(mock_client, media_type):
    view = _pick_view(mock_client, [_item(media_type=media_type)])
    interaction = make_interaction()
    interaction.data = {"values": [view.select.options[0].value]}

    await view._on_select(interaction)

    kwargs = _sent_kwargs(interaction)
    assert kwargs["ephemeral"] is True
    action = kwargs["view"]
    assert isinstance(action, TitleActionView)
    assert action.children == [action.download_button, action.follow_button]
    assert action.follow_button.label == FOLLOW_LABEL
    embed = kwargs["embed"]
    assert embed.thumbnail.url == poster_url(_POSTER, PosterSize.THUMBNAIL)
    assert embed.description == "Sand."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "item",
    [
        _item(on_watchlist=True, watchlist_kind=WatchlistKind.FOLLOWING),
        _movie(paused=True),
        _followed(5),
    ],
)
async def test_select_listed_title_offers_stop(mock_client, item):
    action = await _pick_first(mock_client, item)

    assert action.follow_button.label == UNFOLLOW_LABEL


@pytest.mark.asyncio
async def test_select_title_without_poster_has_no_thumbnail(mock_client):
    view = _pick_view(mock_client, [_item(poster_path=None)])
    interaction = make_interaction()
    interaction.data = {"values": [view.select.options[0].value]}

    await view._on_select(interaction)

    assert _sent_kwargs(interaction)["embed"].thumbnail.url is None


@pytest.mark.asyncio
async def test_select_handles_malformed_data(mock_client):
    view = _pick_view(mock_client, [_item()])
    interaction = make_interaction()
    interaction.data = {}

    await view._on_select(interaction)

    assert interaction.response.send_message.call_args.kwargs.get("ephemeral") is True
    interaction.followup.send.assert_not_awaited()


# --- title actions: auto-download ---


def _action_view(mock_client, item, on_watchlist: bool = False) -> TitleActionView:
    return TitleActionView(mock_client, item, results_per_resolution=5, on_watchlist=on_watchlist)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("media_type", "defaults"),
    [(MediaType.SHOW, _NEW_ONLY_FOLLOW), (MediaType.MOVIE, MovieFollowRequest())],
)
async def test_one_tap_starts_with_the_defaults(mock_client, media_type, defaults):
    mock_client.add_to_watchlist = AsyncMock(return_value=_saved(1, media_type))
    mock_client.follow = AsyncMock(return_value=_saved(1, media_type))
    view = _action_view(mock_client, _item(media_type=media_type))
    interaction = make_interaction()

    await view.follow_button.callback(interaction)

    mock_client.add_to_watchlist.assert_awaited_once_with(
        media_type,
        1,
        WatchlistAddRequest(title="Dune", year="2021", poster_path=_POSTER, overview="Sand."),
    )
    mock_client.follow.assert_awaited_once_with(media_type, 1, defaults)
    assert view.follow_button.label == UNFOLLOW_LABEL
    interaction.edit_original_response.assert_awaited_once_with(view=view)


@pytest.mark.asyncio
async def test_start_stops_when_the_title_cannot_be_listed(mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=None)
    mock_client.follow = AsyncMock()
    view = _action_view(mock_client, _item())
    interaction = make_interaction()

    await view.follow_button.callback(interaction)

    mock_client.follow.assert_not_awaited()
    assert view.follow_button.label == FOLLOW_LABEL
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True


@pytest.mark.asyncio
async def test_failed_start_leaves_nothing_on_the_list(mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=_saved())
    mock_client.follow = AsyncMock(return_value=None)
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    view = _action_view(mock_client, _item())
    interaction = make_interaction()

    await view.follow_button.callback(interaction)

    mock_client.remove_from_watchlist.assert_awaited_once_with(MediaType.MOVIE, 1)
    assert view.follow_button.label == FOLLOW_LABEL
    assert interaction.followup.send.call_args.kwargs.get("ephemeral") is True


@pytest.mark.asyncio
@pytest.mark.parametrize(("removed", "label"), [(True, FOLLOW_LABEL), (False, UNFOLLOW_LABEL)])
async def test_stop_takes_the_title_off_the_list(mock_client, removed, label):
    mock_client.remove_from_watchlist = AsyncMock(return_value=removed)
    view = _action_view(mock_client, _item(media_type=MediaType.SHOW), on_watchlist=True)
    interaction = make_interaction()

    await view.follow_button.callback(interaction)

    mock_client.remove_from_watchlist.assert_awaited_once_with(MediaType.SHOW, 1)
    assert view.follow_button.label == label
    assert interaction.followup.send.await_count == (0 if removed else 1)


@pytest.mark.asyncio
async def test_one_tap_keeps_a_title_that_was_started_since(mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=_followed(1))
    mock_client.follow = AsyncMock()
    mock_client.remove_from_watchlist = AsyncMock()
    view = _action_view(mock_client, _item(media_type=MediaType.SHOW))

    await view.follow_button.callback(make_interaction())

    mock_client.follow.assert_not_awaited()
    mock_client.remove_from_watchlist.assert_not_awaited()
    assert view.follow_button.label == UNFOLLOW_LABEL


@pytest.mark.asyncio
async def test_a_double_press_counts_once(mock_client):
    mock_client.add_to_watchlist = AsyncMock(return_value=_saved())

    async def follow(*_args):
        await asyncio.sleep(0)
        return _saved()

    mock_client.follow = AsyncMock(side_effect=follow)
    mock_client.remove_from_watchlist = AsyncMock(return_value=True)
    view = _action_view(mock_client, _item())

    await asyncio.gather(*(view.follow_button.callback(make_interaction()) for _ in range(2)))

    mock_client.follow.assert_awaited_once()
    mock_client.remove_from_watchlist.assert_not_awaited()
    assert view.follow_button.label == UNFOLLOW_LABEL


# --- title actions: download ---


@pytest.mark.asyncio
async def test_download_movie_runs_torrent_search(mock_client):
    view = _action_view(mock_client, _item())
    interaction = make_interaction()

    with patch("medialab_bot.views.discover.run_torrent_search", new=AsyncMock()) as search:
        await view.download_button.callback(interaction)

    interaction.response.defer.assert_awaited_once()
    kwargs = search.call_args.kwargs
    assert kwargs["title"] == "Dune"
    assert kwargs["year"] == "2021"
    assert kwargs["media_type"] is MediaType.MOVIE
    assert kwargs["tmdb_id"] == 1


@pytest.mark.asyncio
async def test_download_show_opens_scope_menus(mock_client):
    view = _action_view(mock_client, _item(media_type=MediaType.SHOW))
    interaction = make_interaction()

    with patch("medialab_bot.views.discover.prompt_show_scope", new=AsyncMock()) as scope:
        await view.download_button.callback(interaction)

    kwargs = scope.call_args.kwargs
    assert kwargs["title"] == "Dune"
    assert kwargs["tmdb_id"] == 1


# --- /watchlist ---


@pytest.mark.asyncio
async def test_watchlist_lists_items_with_select(mock_client, mock_config):
    mock_client.list_watchlist = AsyncMock(
        return_value=WatchlistResponse(items=[_movie(1), _followed(2)])
    )
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.watchlist.callback(cog, interaction, media_type=None)

    mock_client.list_watchlist.assert_awaited_once_with(media_type=None)
    kwargs = _sent_kwargs(interaction)
    assert kwargs["ephemeral"] is True
    assert isinstance(kwargs["view"], TitlePickView)
    assert len(kwargs["view"].select.options) == 2
    lines = kwargs["embed"].description.splitlines()
    assert len(lines) == 2
    assert all(PAUSED_MARKER not in line for line in lines)
    assert all(PAUSED_MARKER not in (o.description or "") for o in kwargs["view"].select.options)


@pytest.mark.asyncio
async def test_watchlist_filters_by_type(mock_client, mock_config):
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[_followed()]))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.watchlist.callback(cog, interaction, media_type=_SHOW)

    mock_client.list_watchlist.assert_awaited_once_with(media_type=MediaType.SHOW)
    assert "Shows" in _sent_kwargs(interaction)["embed"].title


@pytest.mark.asyncio
async def test_watchlist_line_shows_paused_and_last_submitted(mock_client, mock_config):
    items = [_followed(1, last_submitted="S02E05"), _movie(2, paused=True), _saved(3), _movie(4)]
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=items))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.watchlist.callback(cog, interaction, media_type=None)

    lines = _sent_kwargs(interaction)["embed"].description.splitlines()
    assert "S02E05" in lines[0]
    assert [PAUSED_MARKER in line for line in lines] == [False, True, True, False]


@pytest.mark.asyncio
async def test_watchlist_empty_says_so(mock_client, mock_config):
    mock_client.list_watchlist = AsyncMock(return_value=WatchlistResponse(items=[]))
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.watchlist.callback(cog, interaction, media_type=None)

    assert "view" not in _sent_kwargs(interaction)


@pytest.mark.asyncio
async def test_watchlist_client_failure_shows_friendly_message(mock_client, mock_config):
    mock_client.list_watchlist = AsyncMock(return_value=None)
    cog = DiscoverCog(mock_client, mock_config)
    interaction = make_interaction()

    await cog.watchlist.callback(cog, interaction, media_type=None)

    assert "view" not in _sent_kwargs(interaction)
    assert "try again" in interaction.followup.send.call_args.args[0].lower()
