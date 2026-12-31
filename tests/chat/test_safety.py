"""Writing never starts, stops or deletes anything; only a button does."""

import pytest
from medialab_contracts import WatchlistResponse

from medialab_bot.phrases import PHRASES
from tests.chat.gateway import CHANGING, changes, followed_show
from tests.test_phrases import TITLES, WITH_TITLE, WITHOUT_TITLE

_FILLERS = {"{title}": "dune", "{person}": "zendaya", "{type}": "movies", "{genre}": "horror"}


def _every_phrase() -> list[str]:
    """Each phrase with its first words, optional ones left out."""
    return [
        " ".join(
            _FILLERS.get(slot, slot if slot == "?" else slot.split("|")[0])
            for slot in phrase.split()
            if slot == "?" or not slot.endswith("?")
        )
        for _, phrases in PHRASES
        for phrase in phrases
    ]


# Whatever is on screen, these agree, insist or pick.
_INSISTING = ["yes", "ok", "do it", "yes delete it", "1", "the first one", "2", "the last one"]


@pytest.mark.parametrize("updates_only", [False, True])
@pytest.mark.parametrize("about", ["dune", "the bear", "the bear season 2", "heat"])
async def test_no_text_ever_changes_anything(mock_client, mick, about, updates_only) -> None:
    if updates_only:
        item = followed_show()
        item.follow.paused = True
        mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    phrases = [p.replace("dune", about) for p in _every_phrase()]
    for text in phrases:
        await mick.write(text)
        for insisting in _INSISTING:
            await mick.write(insisting)
        assert changes(mock_client) == [], text
    # By id: comparing thousands of mocks takes minutes.
    assert {m.id for m in mick.shown} <= {m.id for m in mick.chat.messages}


async def test_the_examples_change_nothing_either(mock_client, mick) -> None:
    for text in [*(t[0] for t in WITH_TITLE), *(t[0] for t in WITHOUT_TITLE), *TITLES]:
        await mick.write(text)
        assert changes(mock_client) == [], text


def test_the_list_of_changing_calls_is_complete(mock_client) -> None:
    """A new gateway call has to be put in one of the two groups."""
    looking_or_easy_to_undo = {
        "attention",
        "browse_show",
        "check_follow",
        "close",
        "discover",
        "discover_genres",
        "get_bot_people",
        "get_pending_notices",
        "get_settings",
        "get_storage",
        "get_transfers",
        "health",
        "library_deletion_plan",
        "library_files",
        "list_jobs",
        "list_library",
        "list_watchlist",
        "movie_release",
        "note_bot_person",
        "pause_follow",
        "person_credits",
        "report_credential",
        "report_notice_results",
        "search_people",
        "search_tmdb",
        "search_tmdb_movie",
        "search_tmdb_show",
        "search_torrents",
        "title_detail",
        "title_jobs",
        "turn_notices_off",
        "turn_notices_on",
        "upcoming",
        "videos",
        "watchlist_episodes",
    }
    calls = {name for name in dir(mock_client) if not name.startswith(("_", "assert", "mock"))}
    calls -= set(dir(object())) | {
        "attach_mock", "call_args", "call_args_list", "call_count", "called", "configure_mock",
        "method_calls", "reset_mock", "return_value", "side_effect",
    }  # fmt: skip
    assert calls == looking_or_easy_to_undo | set(CHANGING)


async def test_a_stranger_is_never_understood(mock_client, mock_config) -> None:
    from tests.chat.person import Person

    stranger = Person(mock_client, mock_config, approved=False)
    for text in ("download dune", "menu", "help", "delete dune", "hi"):
        with pytest.raises(IndexError):
            await stranger.write(text)
    assert stranger.reply.await_count == 5
    assert not [name for name, *_ in mock_client.mock_calls]
