"""What a general user is told, and what waits for an admin."""

import pytest
from medialab_contracts import BestDownloadResult, WatchlistResponse

from medialab_bot.client import RefusedError
from tests.chat.person import Person, Shown

NO = RefusedError("Only an admin of medialab can do that. Nothing was changed.")


async def refused_press(person: Person, label: str) -> Shown:
    """Discord's library hands the error of a press to the view."""
    shown = person.last
    view, button, press = shown.view, shown.button(label), person._interaction(shown)
    with pytest.raises(RefusedError) as refused:
        await button.callback(press)
    await view.on_error(press, refused.value, button)
    return person.last


async def test_a_refused_message_says_so(mock_client, mick) -> None:
    mock_client.get_storage.side_effect = NO
    assert "Only an admin" in (await mick.write("storage")).text


async def test_a_refused_press_says_so(mock_client, mick, caplog) -> None:
    mock_client.stop_seeding.side_effect = NO
    await mick.write("stop seeding")
    assert "Only an admin" in (await refused_press(mick, "Stop seeding")).text
    assert not caplog.records


async def test_how_a_title_stands_needs_no_admin(mock_client, mick) -> None:
    """The list of jobs is for admins; the card says it too."""
    mock_client.list_jobs.side_effect = NO
    shown = await mick.write("is dune 2021 done")
    assert "Dune" in shown.text and "Only an admin" not in shown.text


async def test_a_download_over_the_limit_waits(mock_client, mick) -> None:
    mock_client.download_best.return_value = BestDownloadResult(
        resolution="1080p", waits_for_admin=True
    )
    await mick.write("add get out")
    assert "list of an admin" in (await mick.press("Add to Library")).text


async def test_a_refused_start_leaves_nothing_on_the_list(mock_client, mick) -> None:
    mock_client.list_watchlist.side_effect = None
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[])
    mock_client.follow.side_effect = NO
    await mick.write("keep me posted about the bear")
    assert "Only an admin" in (await refused_press(mick, "Just keep me posted")).text
    mock_client.remove_from_watchlist.assert_awaited_once()
