"""Going through what needs somebody, one by one."""

import pytest
from medialab_contracts import (
    AttentionAction,
    AttentionItem,
    AttentionKind,
    AttentionResponse,
    AttentionResult,
    FoundCopy,
    MediaType,
    OptionsSearch,
    SearchOption,
    StuckReason,
)

from medialab_bot.actions.attention import NOTHING_MESSAGE, STOPPED_MESSAGE
from medialab_bot.actions.library import DONE_WITH_LABEL
from medialab_bot.client import RefusedError
from medialab_bot.schemas.errors import GatewayError
from tests.chat.gateway import DUNE, DUNE_ITEM, changes

A = AttentionAction
STUCK = AttentionItem(
    id="job-1",
    kind=AttentionKind.STUCK_DOWNLOAD,
    media_type=MediaType.MOVIE,
    tmdb_id=DUNE,
    title="Dune",
    year="2021",
    job_id="1",
    text="Alex is waiting for Dune. The copy stopped downloading.",
    actions=[A.TRY_ANOTHER, A.CHOOSE_VERSION, A.GIVE_UP],
)
DONE = AttentionItem(
    id="done-x",
    kind=AttentionKind.DONE_WITH,
    media_type=MediaType.MOVIE,
    tmdb_id=DUNE,
    title="Dune",
    item_id=DUNE_ITEM,
    text="Alex is done with Dune, 8 GB.",
    actions=[A.DELETE, A.KEEP],
)
PERSON = AttentionItem(
    id="person-x", kind=AttentionKind.NEW_PERSON, title="*Kim*", text='"*Kim*" wants to use it.'
)


@pytest.fixture
def items(mock_client):
    """What needs somebody; an item that was dealt with is gone."""
    left = [STUCK, DONE, PERSON]
    mock_client.attention.side_effect = lambda: AttentionResponse(items=list(left))

    async def deal(item_id, action):
        left[:] = [item for item in left if item.id != item_id]
        return AttentionResult(text=f"{action.value} is done.")

    mock_client.deal_with.side_effect = deal
    return left


async def test_one_after_the_other(mock_client, mick, items) -> None:
    first = await mick.write("attention")
    assert first.text.startswith("**1 of 3** - Alex is waiting for Dune.")
    assert first.buttons[:5] == ["Try another copy", "Choose a version", "Give up", "Skip", "Stop"]
    assert changes(mock_client) == []
    second = await mick.press("Try another copy")
    mock_client.deal_with.assert_awaited_once_with("job-1", A.TRY_ANOTHER)
    assert first.buttons == []
    lines = second.text.splitlines()
    assert lines[0] == "try\\_another is done."
    assert lines[1].startswith("**1 of 2** - Alex is done with Dune")
    third = await mick.press("Skip")
    assert "**2 of 2**" in third.text and "\\*Kim\\*" in third.text
    assert third.buttons == ["Website", "Skip", "Stop"]
    end = await mick.press("Skip")
    assert "You skipped 2; write `attention` to see them again." in end.text
    assert "**1 of 2**" in (await mick.write("attention")).text


async def test_stopping_and_nothing_to_do(mock_client, mick, items) -> None:
    await mick.write("what needs attention")
    assert (await mick.press("Stop")).content == STOPPED_MESSAGE
    assert changes(mock_client) == []
    items.clear()
    assert (await mick.write("attention")).content == NOTHING_MESSAGE


async def test_a_refused_press_says_why_and_shows_what_is_left(mock_client, mick, items) -> None:
    refusal = GatewayError(code="INVALID_INPUT", detail="No other good copy.", status_code=409)
    mock_client.deal_with.side_effect = [refusal]
    await mick.write("attention")
    again = await mick.press("Try another copy")
    assert again.text.startswith("No other good copy.\n**1 of 3** - Alex is waiting")


async def test_a_gateway_that_is_away(mock_client, mick, items) -> None:
    await mick.write("attention")
    mock_client.deal_with.side_effect = [None]
    away = await mick.press("Give up")
    assert "does not answer" in away.text
    assert "Alex is waiting" in (await mick.press("Next", on=away)).text
    mock_client.attention.side_effect = [None]
    assert "does not answer" in (await mick.write("attention")).text


async def test_choosing_a_version_replaces_the_failed_download(mock_client, mick, items) -> None:
    await mick.write("attention")
    versions = await mick.press("Choose a version")
    assert "replaces the failed download" in versions.text and "Next" in versions.buttons
    assert changes(mock_client) == []
    await mick.pick("1080p", on=versions)
    await mick.press("Replace")
    assert mock_client.redo.await_args.args[0] == "1"
    assert "Alex is done with Dune" in (await mick.press("Next", on=versions)).text


async def test_deleting_shows_the_files_first(mock_client, mick, items) -> None:
    items.pop(0)
    await mick.write("attention")
    plan = await mick.press("Delete")
    assert "cannot be undone" in plan.text and "Next" in plan.buttons
    assert changes(mock_client) == []
    gone = await mick.press("Delete")
    assert changes(mock_client) == ["delete_from_library"]
    assert gone.buttons == ["Next"]
    assert "*Kim" in (await mick.press("Next")).text


async def test_keeping_the_files_goes_on_as_well(mock_client, mick, items) -> None:
    items.pop(0)
    await mick.write("attention")
    await mick.press("Delete")
    assert (await mick.press("Keep it")).buttons == ["Next"]
    assert changes(mock_client) == []


@pytest.mark.parametrize(("position", "label"), [(0, "Choose a version"), (1, "Delete")])
async def test_an_old_button_shows_what_is_left(mock_client, mick, items, position, label) -> None:
    del items[:position]
    await mick.write("attention")
    items.pop(0)
    after = await mick.press(label)
    assert after.text.startswith("Already taken care of.\n**1 of")
    mock_client.search_torrents.assert_not_awaited()
    mock_client.library_deletion_plan.assert_not_awaited()


async def test_whoever_may_not_delete_tells_the_admins(mock_client, mick) -> None:
    mock_client.library_deletion_plan.side_effect = RefusedError("Only an admin can do that.")
    mock_client.done_with.return_value = AttentionResult(text="Thank you. Sam decides.")
    offer = await mick.write("we're done with dune")
    assert offer.buttons[0] == DONE_WITH_LABEL and changes(mock_client) == []
    assert (await mick.press(DONE_WITH_LABEL)).text.startswith("Thank you. Sam decides.")
    mock_client.done_with.assert_awaited_once_with(DUNE_ITEM)


async def test_an_admin_who_is_done_with_a_title_sees_the_plan(mock_client, mick) -> None:
    assert "cannot be undone" in (await mick.write("done with dune")).text
    assert changes(mock_client) == []


async def test_a_download_that_may_be_another_show(mock_client, mick, items) -> None:
    held = STUCK.model_copy(update={"actions": [A.RIGHT_SHOW, A.WRONG_SHOW]})
    items[:] = [held]
    first = await mick.write("attention")
    assert first.buttons[:2] == ["It's the right one", "Wrong show"]
    await mick.press("Wrong show")
    mock_client.deal_with.assert_awaited_once_with("job-1", A.WRONG_SHOW)


def _episodes(*numbers: int, actions=(A.TRY_ANOTHER, A.KEEP_WAITING, A.GIVE_UP)):
    return [
        AttentionItem(
            id=f"job-e{n}",
            kind=AttentionKind.STUCK_DOWNLOAD,
            media_type=MediaType.SHOW,
            tmdb_id=7,
            title="Stick",
            season=6,
            episode=n,
            reason=StuckReason.NOBODY_SHARES,
            text=f"Stick S6 E{n} is stuck.",
            actions=list(actions),
        )
        for n in numbers
    ]


@pytest.fixture
def several(mock_client, items):
    items[:] = [*_episodes(*range(1, 13)), DONE]
    mock_client.deal_with_several.return_value = AttentionResult(text="Working on 12.")
    return items


async def test_the_same_problem_is_one_message(mock_client, mick, several) -> None:
    first = await mick.write("attention")
    assert first.text.startswith("**1 of 2** - Stick: Nobody shares these, 12 downloads. S6 E1,")
    assert first.text.endswith("S6 E10 and 2 more")
    assert first.buttons[:6] == [
        "Try another copy (all)",
        "Keep waiting (all)",
        "Give up (all)",
        "One by one",
        "Skip",
        "Stop",
    ]
    after = await mick.press("Try another copy (all)")
    mock_client.deal_with_several.assert_awaited_once_with(
        MediaType.SHOW, 7, [f"job-e{n}" for n in range(1, 13)], A.TRY_ANOTHER
    )
    # They are still on the list for as long as it is carried out.
    assert after.text.startswith("Working on 12. It goes on by itself.")
    assert "**2 of 2** - Alex is done with Dune" in after.text


async def test_giving_up_on_all_is_asked_first(mock_client, mick, several) -> None:
    await mick.write("attention")
    asked = await mick.press("Give up (all)")
    assert "Give up on 12 downloads of Stick?" in asked.text
    mock_client.deal_with_several.assert_not_awaited()
    assert "**1 of 2**" in (await mick.press("Back")).text
    await mick.press("Give up (all)")
    await mick.press("Give up (12)")
    assert mock_client.deal_with_several.await_args.args[3] is A.GIVE_UP


async def test_one_by_one_after_all(mock_client, mick, several) -> None:
    several[:] = [*_episodes(1, 2), DONE]
    await mick.write("attention")
    first = await mick.press("One by one")
    assert first.text == "**1 of 3** - Stick S6 E1 is stuck."
    second = await mick.press("Keep waiting")
    mock_client.deal_with.assert_awaited_once_with("job-e1", A.KEEP_WAITING)
    assert "**1 of 2** - Stick S6 E2 is stuck." in second.text
    mock_client.deal_with_several.assert_not_awaited()


async def test_only_those_that_offer_it(mock_client, mick, several) -> None:
    several[:] = [*_episodes(1, 2), *_episodes(3, actions=[A.GIVE_UP])]
    first = await mick.write("attention")
    assert first.buttons[:3] == ["Try another copy (2)", "Keep waiting (2)", "Give up (all)"]
    await mick.press("Keep waiting (2)")
    assert mock_client.deal_with_several.await_args.args[2] == ["job-e1", "job-e2"]
    # The one that did not offer it is still asked about.
    assert mick.last.text.endswith("**2 of 2** - Stick S6 E3 is stuck.")


async def test_what_arrived_is_not_thrown_away_by_one_tap(mock_client, mick, several) -> None:
    several[:] = [item.model_copy(update={"progress": 0.4}) for item in _episodes(1, 2)]
    await mick.write("attention")
    asked = await mick.press("Try another copy (all)")
    assert "What arrived of them so far is deleted" in asked.text
    mock_client.deal_with_several.assert_not_awaited()
    await mick.press("Try another copy (2)")
    mock_client.deal_with_several.assert_awaited_once()


async def test_two_copies_of_a_movie_have_no_codes(mock_client, mick, several) -> None:
    copies = [STUCK.model_copy(update={"id": f"job-{n}"}) for n in "ab"]
    several[:] = [c.model_copy(update={"reason": StuckReason.NOBODY_SHARES}) for c in copies]
    first = await mick.write("attention")
    assert first.text == "**1 of 1** - Dune: Nobody shares these, 2 downloads."


def _search(**more) -> OptionsSearch:
    asked = {
        "id": "s1",
        "options": [SearchOption.LOWER_QUALITY],
        "total": 2,
        "text": "Found for 1 of 2",
    }
    return OptionsSearch(media_type=MediaType.SHOW, tmdb_id=7, title="Stick", **{**asked, **more})


async def test_only_an_admin_gets_other_options(mock_client, mick, several) -> None:
    assert "Other options" not in (await mick.write("attention")).buttons


async def test_searching_with_other_options(mock_client, mick, several) -> None:
    several[:] = _episodes(1, 2)
    mock_client.attention.side_effect = lambda: AttentionResponse(
        items=list(several), can_search=True
    )
    mock_client.search_with_options.return_value = AttentionResult(text="The search has started.")
    await mick.write("attention")
    asked = await mick.press("Other options")
    assert "Search again for 2 of Stick" in asked.text
    mock_client.search_with_options.assert_not_awaited()
    after = await mick.press("Lower quality")
    request = mock_client.search_with_options.await_args.args[2]
    assert (request.item_ids, request.options) == (
        ["job-e1", "job-e2"],
        [SearchOption.LOWER_QUALITY],
    )
    assert after.text.startswith("The search has started. Write `attention` in a few minutes")


async def test_what_was_found_comes_first(mock_client, mick, several) -> None:
    found = [FoundCopy(item_id="job-e1", season=6, episode=1, release_name="x")]
    searches = [_search(), _search(is_running=False, found=found, details="1 GB.")]
    mock_client.attention.side_effect = lambda: AttentionResponse(
        items=list(several), can_search=True, search=searches[0]
    )
    mock_client.accept_found.return_value = AttentionResult(text="Started for 1.")
    mock_client.forget_search.return_value = AttentionResult(text="Nothing was changed.")
    running = await mick.write("attention")
    assert running.buttons[:2] == ["End the search", "Next"]
    assert (await mick.press("Next")).text.startswith("**1 of 2**")
    searches.pop(0)
    over = await mick.write("attention")
    assert over.text == "Stick: Found for 1 of 2. 1 GB."
    after = await mick.press("Get it")
    # What is being fetched is not asked about again.
    assert after.text.startswith("Started for 1.") and "11 downloads" in after.text
    mock_client.accept_found.assert_awaited_once_with(MediaType.SHOW, 7, "s1")
    await mick.write("attention")
    await mick.press("End the search")
    mock_client.forget_search.assert_awaited_once_with(MediaType.SHOW, 7)


async def test_a_refused_or_lost_answer_for_all(mock_client, mick, several) -> None:
    refusal = GatewayError(code="INVALID_INPUT", detail="Still being carried out.", status_code=409)
    mock_client.deal_with_several.side_effect = [refusal, None]
    await mick.write("attention")
    again = await mick.press("Keep waiting (all)")
    assert again.text.startswith("Still being carried out.\n**1 of 2**")
    away = await mick.press("Keep waiting (all)")
    assert "does not answer" in away.text
    assert "**1 of 2**" in (await mick.press("Next", on=away)).text
