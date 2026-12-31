"""What a general user is told, and what waits for an admin."""

from medialab_contracts import BestDownloadResult, FollowLevel, WatchlistResponse

from medialab_bot.client import RefusedError
from tests.chat.gateway import followed_show

NO = RefusedError("Only an admin of medialab can do that.")


async def test_a_refused_message_says_so(mock_client, mick) -> None:
    mock_client.get_storage.side_effect = NO
    assert "Only an admin" in (await mick.write("storage")).text


async def test_a_refused_press_says_so(mock_client, mick, caplog) -> None:
    mock_client.stop_seeding.side_effect = NO
    await mick.write("stop seeding")
    assert "Only an admin" in (await mick.press("Stop seeding")).text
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
    assert "Only an admin" in (await mick.press("Just keep me posted")).text
    mock_client.remove_from_watchlist.assert_awaited_once()


async def test_a_refusal_takes_the_place_of_the_note(mock_client, mick) -> None:
    mock_client.check_follow.side_effect = NO
    mock_client.list_watchlist.side_effect = None
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[followed_show()])
    await mick.write("coming up")
    await mick.pick("The Bear")
    before = len(mick.shown)
    assert "Only an admin" in (await mick.press("Check now")).text
    assert len(mick.shown) == before + 1


async def test_lists_for_admins_lead_to_what_was_added(mock_client, mick) -> None:
    mock_client.list_jobs.side_effect = NO
    mock_client.get_transfers.side_effect = NO
    for text in ("jobs", "downloads"):
        assert "Coming Up" in (await mick.write(text)).text


async def test_a_title_with_news_only_can_be_added(mock_client, mick) -> None:
    item = followed_show()
    item.follow.paused = True
    mock_client.list_watchlist.side_effect = None
    mock_client.list_watchlist.return_value = WatchlistResponse(items=[item])
    mock_client.resume_follow.side_effect = NO
    await mick.write("resume the bear")
    assert "Only an admin" not in (await mick.press("Add to Library")).text
    asked = mock_client.follow.await_args.args[2]
    assert (asked.level, asked.start) == (FollowLevel.DOWNLOAD, item.follow.start)
