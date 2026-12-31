"""The Discord client: nothing registered, a menu that survives a restart."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from medialab_contracts import PendingNotice

from medialab_bot.bot import MedialabBot
from medialab_bot.views.base import ActButton
from medialab_bot.views.menu import AttentionView, MenuView
from tests.helpers import make_interaction

GUILD_ID = 5
BUTTONS = [
    "Popular",
    "Release dates",
    "Coming Up",
    "Library",
    "Downloads",
    "Jobs",
    "Needs attention",
    "Storage",
    "Stop seeding",
    "Delete",
    "Messages on/off",
    "Website",
    "Clear chat",
]


@pytest.fixture
async def bot(mock_client, mock_config) -> MedialabBot:
    mock_config.discord_guild_id = GUILD_ID
    mock_config.notice_poll_seconds = 30
    return MedialabBot(mock_client, mock_config)


async def test_no_commands_exist_and_old_ones_are_removed(bot, mocker) -> None:
    sync = mocker.patch.object(bot.tree, "sync", AsyncMock(return_value=[]))
    mocker.patch.object(bot, "wait_until_ready", AsyncMock())
    mocker.patch.object(bot, "add_cog", AsyncMock())
    await bot.setup_hook()
    assert bot.tree.get_commands() == []
    assert bot.tree.get_commands(guild=MagicMock(id=GUILD_ID)) == []
    assert not bot.commands, "a typed help command would list what the bot does"
    guilds = [call.kwargs.get("guild") for call in sync.await_args_list]
    assert guilds[0] is None
    assert guilds[1].id == GUILD_ID
    assert len(bot.persistent_views) == 3


async def test_a_failed_removal_of_old_commands_does_not_stop_the_bot(bot, mocker, caplog) -> None:
    refused = discord.Forbidden(MagicMock(status=403), "Missing Access")
    sync = mocker.patch.object(bot.tree, "sync", AsyncMock(side_effect=refused))
    mocker.patch.object(bot, "add_cog", AsyncMock())
    await bot.setup_hook()
    assert sync.await_count == 2
    assert "may still be visible" in caplog.text


async def test_a_message_never_reaches_a_text_command(bot, mocker) -> None:
    handle = mocker.patch.object(bot._conversation, "handle", AsyncMock())
    process = mocker.patch.object(bot, "process_commands", AsyncMock())
    message = MagicMock()
    await bot.on_message(message)
    handle.assert_awaited_once_with(message, bot.user)
    process.assert_not_awaited()


async def test_the_menu_has_every_button(bot) -> None:
    menu = MenuView(bot.actions, timeout=None)
    assert [button.label for button in menu.children] == BUTTONS
    assert menu.is_persistent()


async def test_a_menu_sent_under_the_old_name_still_answers(bot) -> None:
    ids = {b.label: b.custom_id for b in MenuView(bot.actions, timeout=None).children}
    assert ids["Coming Up"] == "menu:watchlist"
    assert ids["Release dates"] == "menu:upcoming"
    assert len(set(ids.values())) == len(ids)


async def test_a_sent_menu_is_not_kept_forever(bot) -> None:
    """The one registered at startup answers its buttons afterwards."""
    assert MenuView(bot.actions).timeout


@pytest.mark.parametrize(
    ("button", "answers"),
    [
        ("Popular", ["Movies", "Shows"]),
        ("Coming Up", ["Movies", "Shows", "Both"]),
        ("Library", ["Movies", "Shows", "Both"]),
        ("Jobs", ["Latest", "Downloading", "Need attention", "Failed", "Done"]),
        ("Messages on/off", ["On", "Off"]),
    ],
)
async def test_some_buttons_ask_first(mick, button, answers) -> None:
    await mick.write("menu")
    assert (await mick.press(button)).buttons == answers


async def test_every_menu_button_answers(mock_client, mick) -> None:
    menu = await mick.write("menu")
    for label in BUTTONS:
        await mick.press(label, on=menu)
        assert mick.last is not menu, label


async def test_an_answer_passes_its_filter_on(mock_client, mick) -> None:
    await mick.write("menu")
    await mick.press("Jobs")
    await mick.press("Need attention")
    mock_client.attention.assert_awaited_once()
    await mick.write("menu")
    await mick.press("Jobs")
    await mick.press("Failed")
    mock_client.list_jobs.assert_awaited_once_with(status="FAILED")


@pytest.mark.parametrize(
    ("fields", "labels"),
    [({"show_attention": True}, ["Show me"]), ({"show_menu": True}, BUTTONS), ({}, None)],
)
async def test_a_message_has_the_buttons_it_asks_for(bot, fields, labels) -> None:
    notice = PendingNotice(id=1, recipient_id="1", content="x", nonce="n", **fields)
    view = bot._view_of(notice)
    assert (view and [button.label for button in view.children]) == labels


async def test_show_me_works_after_a_restart(bot) -> None:
    view = AttentionView(bot.actions, timeout=None)
    assert view.is_persistent()
    assert view.children[0].custom_id == "attention:show"


async def test_the_menu_of_everyone_is_one_object(mock_client, mock_config) -> None:
    """After a restart Discord hands every old menu to the same view, so one
    person's running press must not swallow another's."""
    started, gate = asyncio.Event(), asyncio.Event()

    async def act(reply) -> None:
        if reply.user_id == 1:
            started.set()
            await gate.wait()
        done.append(reply.user_id)

    done: list[int] = []
    button = ActButton("x", act)

    def pressed_by(user_id: int) -> MagicMock:
        interaction = make_interaction()
        interaction.user.id = user_id
        return interaction

    first = asyncio.create_task(button.callback(pressed_by(1)))
    await started.wait()
    await button.callback(pressed_by(2))
    await button.callback(pressed_by(1))
    assert done == [2]
    gate.set()
    await first
    assert done == [2, 1]
