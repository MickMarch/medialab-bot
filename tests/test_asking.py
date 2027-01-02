"""Every call says who it is for, and a refusal reaches them in words."""

import asyncio

import httpx
import pytest
from medialab_contracts import (
    PERSON_HEADER,
    AttentionAction,
    AttentionResult,
    BotPersonSeenRequest,
    FollowRequest,
    FollowStart,
    MediaType,
    OptionsSearchRequest,
    SearchOption,
)

from medialab_bot.client import OrchestratorClient, RefusedError, answer_for
from medialab_bot.memory import Memory
from medialab_bot.views.base import Place, Reply

ALEX = 11
SAM = 22


class Gateway:
    """Notes who each call was for."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str | None]] = []
        self.answer = httpx.Response(500)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append((request.url.path, request.headers.get(PERSON_HEADER)))
        return self.answer

    def refuses(self, code: str, detail: str = "", status: int = 403) -> None:
        body = {"status": "error", "code": code, "detail": detail}
        self.answer = httpx.Response(status, json=body)


@pytest.fixture
def gateway() -> Gateway:
    return Gateway()


@pytest.fixture
async def client(gateway):
    async with OrchestratorClient("http://gateway", "key") as client:
        client._http._transport = httpx.MockTransport(gateway)
        yield client


def answering(user_id: int) -> Reply:
    return Reply(None, Memory().of(user_id), user_id, Place(None, 1))


async def test_an_answer_asks_for_the_person_who_wrote(client, gateway) -> None:
    answering(ALEX)
    await client.search_tmdb("dune")
    assert gateway.asked[-1][1] == f"discord:{ALEX}"


async def test_two_people_at_once_stay_apart(client, gateway) -> None:
    async def ask(user_id: int) -> None:
        answering(user_id)
        for _ in range(3):
            await asyncio.sleep(0)
            await client.search_people(str(user_id))

    seen = {}

    def note(request: httpx.Request) -> httpx.Response:
        seen.setdefault(request.url.params["query"], set()).add(request.headers[PERSON_HEADER])
        return httpx.Response(500)

    client._http._transport = httpx.MockTransport(note)
    await asyncio.gather(asyncio.create_task(ask(ALEX)), asyncio.create_task(ask(SAM)))
    assert seen == {str(ALEX): {f"discord:{ALEX}"}, str(SAM): {f"discord:{SAM}"}}


async def test_what_the_bot_needs_itself_is_for_nobody(client, gateway) -> None:
    answer_for(ALEX)
    await client.get_settings()
    await client.get_bot_people()
    await client.note_bot_person(ALEX, BotPersonSeenRequest(username="a", display_name="A"))
    assert [who for _, who in gateway.asked] == [None, None, None]
    await client.upcoming()
    assert gateway.asked[-1][1] == f"discord:{ALEX}"


async def test_outside_an_answer_nobody_is_named(client, gateway) -> None:
    async def poll() -> None:
        await client.get_pending_notices()

    await asyncio.create_task(poll())
    assert gateway.asked[-1][1] is None


@pytest.mark.parametrize(
    ("code", "status", "told"),
    [
        ("ADMIN_ONLY", 403, "Only an admin of medialab can do that"),
        ("NOT_YOURS", 403, "Sam added this title"),
        ("SIGNED_OUT", 401, "let you in"),
    ],
)
async def test_a_refusal_is_told(client, gateway, code, status, told) -> None:
    gateway.refuses(code, "Sam added this title, so only they can.", status)
    answer_for(ALEX)
    for call in (
        client.list_jobs(),
        client.stop_seeding(),
        client.remove_from_watchlist(MediaType.MOVIE, 1),
        client.follow(MediaType.SHOW, 1, FollowRequest(start=FollowStart(mode="beginning"))),
    ):
        with pytest.raises(RefusedError, match=told):
            await call


async def test_a_name_cannot_hold_a_link(client, gateway) -> None:
    gateway.refuses("NOT_YOURS", "[Sam](https://evil.example) added this title.")
    answer_for(ALEX)
    with pytest.raises(RefusedError, match=r"\\\[Sam\\\]"):
        await client.list_jobs()


async def test_a_wrong_api_key_is_no_refusal_of_the_person(client, gateway) -> None:
    gateway.refuses("INVALID_API_KEY", status=401)
    answer_for(ALEX)
    assert await client.list_jobs() is None
    gateway.answer = httpx.Response(403, text="<html>")
    assert await client.list_jobs() is None
    gateway.answer = httpx.Response(403, json=["odd"])
    assert await client.list_jobs() is None


async def test_what_goes_on_by_itself_is_accepted(gateway, client):
    request = OptionsSearchRequest(item_ids=["job-1"], options=[SearchOption.LOWER_QUALITY])
    title = (MediaType.SHOW, 7)
    gateway.answer = httpx.Response(202, json={"text": "Started for 1."})
    for answer in (
        await client.deal_with_several(*title, ["job-1"], AttentionAction.GIVE_UP),
        await client.search_with_options(*title, request),
        await client.accept_found(*title, "s1"),
    ):
        assert answer == AttentionResult(text="Started for 1.")
    gateway.answer = httpx.Response(200, json={"text": "Nothing was changed."})
    assert (await client.forget_search(*title)).text == "Nothing was changed."
