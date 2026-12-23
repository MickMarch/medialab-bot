"""Changing the address of the web page: with the form, or by writing and one button."""

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from medialab_contracts import SettingView

from medialab_bot.home_address import is_home_address
from medialab_bot.phrases import Intent, understand
from medialab_bot.views.base import FAILED_MESSAGE
from tests.chat.gateway import changes

SERVICE = ("medialab-orchestrator", "web_address")
AWAY = ["http://medialab.example.com", "8.8.8.8", "134744072", "0x08080808", "http://a@10.0.0.1"]


@pytest.fixture(autouse=True)
def _saves(mock_client) -> None:
    def save(service: str, key: str, value: str) -> SettingView:
        return SettingView(
            key=key,
            value=f"http://{value}:8081",
            default="",
            source="override",
            type="str",
            description="",
            applies="",
        )

    mock_client.set_setting.side_effect = save


async def test_the_form(mock_client, mick) -> None:
    await mick.write("link")
    await mick.press("Change address")
    assert mick.form.line.default == "http://192.0.2.7:8081"
    assert changes(mock_client) == []
    shown = await mick.fill(" 192.168.1.20 ")
    assert "Saved. http://192.168.1.20:8081" in shown.text
    mock_client.set_setting.assert_awaited_once_with(*SERVICE, "192.168.1.20")


async def test_written_it_asks_first(mock_client, mick) -> None:
    asked = await mick.write("change the link to 192.168.1.20")
    assert "`192.168.1.20`" in asked.text
    for insisting in ("yes", "ok", "do it"):
        await mick.write(insisting)
    assert changes(mock_client) == []
    await mick.press("Save", on=asked)
    mock_client.set_setting.assert_awaited_once_with(*SERVICE, "192.168.1.20")


async def test_without_an_address_the_button_is_offered(mick) -> None:
    assert (await mick.write("change the link")).buttons[0] == "Change address"


@pytest.mark.parametrize("address", AWAY)
async def test_an_address_elsewhere_is_never_taken(mock_client, mick, address) -> None:
    asked = await mick.write(f"change the link to {address}")
    assert "not an address at home" in asked.text and "Save" not in asked.buttons
    await mick.press("Change address")
    assert "not an address at home" in (await mick.fill(address)).text
    assert changes(mock_client) == []


async def test_refused_by_the_gateway(mock_client, mick) -> None:
    mock_client.set_setting.side_effect = None
    mock_client.set_setting.return_value = None
    await mick.write("link")
    await mick.press("Change address")
    assert "did not answer, or did not take" in (await mick.fill("192.168.1.20")).text


async def test_a_stranger_cannot_send_the_form(mick) -> None:
    await mick.write("link")
    await mick.press("Change address")
    interaction = MagicMock()
    interaction.client.door.admits = AsyncMock(return_value=False)
    assert not await mick.form.interaction_check(interaction)


async def test_a_form_that_fails_says_so(mick, caplog) -> None:
    await mick.write("link")
    await mick.press("Change address")
    with caplog.at_level(logging.CRITICAL):
        await mick.form.on_error(mick._interaction(mick.last), RuntimeError("x"))
    assert mick.last.content == FAILED_MESSAGE


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("change the link to 192.168.1.20", "192.168.1.20"),
        ("Set the address of the website to http://192.168.1.20:8081", "http://192.168.1.20:8081"),
        ("please update the web link to GamingPC.local", "GamingPC.local"),
        ("can you change the link to 192.168.1.20?", "192.168.1.20"),
        ("change the link to 192.168.1.20.", "192.168.1.20"),
        ("change the link to <http://192.168.1.20:8081>", "http://192.168.1.20:8081"),
        ("change the link to 192.168.1.20 please", "192.168.1.20"),
        ("change web_address to 192.168.1.20", "192.168.1.20"),
        ("set the web address to `192.168.1.20`", "192.168.1.20"),
        ("change the address", None),
    ],
)
def test_the_phrases(text, address) -> None:
    request = understand(text)
    assert (request.intent, request.address) == (Intent.CHANGE_WEBSITE, address)


@pytest.mark.parametrize("text", ["Welcome to Wrexham", "Back to the Future", "A Link to 10.0.0.1"])
def test_titles_stay_titles(text) -> None:
    assert understand(text).intent is Intent.FIND


@pytest.mark.parametrize(
    "text", ["192.168.1.20", "http://10.0.0.5:8081/", "100.64.1.2", "gamingpc", "gamingpc.lan"]
)
def test_at_home(text) -> None:
    assert is_home_address(text)


@pytest.mark.parametrize("text", [*AWAY, "localhost", "127.0.0.1", "", "172.32.0.1", "192.168.1"])
def test_not_at_home(text) -> None:
    assert not is_home_address(text)
