"""The Discord client: nothing registered, a menu that survives a restart."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from medialab_bot.bot import MedialabBot
from medialab_bot.views.menu import ChoiceView, MenuView
from tests.helpers import make_interaction

GUILD_ID = 5
BUTTONS = [
    "Popular",
    "Watchlist",
    "Downloads",
    "Jobs",
    "Storage",
    "Stop seeding",
    "Delete",
    "Messages on/off",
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
    assert len(bot.persistent_views) == 2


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
    menu = MenuView(bot.actions)
    assert [button.label for button in menu.children] == BUTTONS
    assert menu.is_persistent()


@pytest.mark.parametrize(
    ("button", "answers"),
    [
        ("Popular", ["Movies", "Shows"]),
        ("Watchlist", ["Movies", "Shows", "Both"]),
        ("Jobs", ["Latest", "Downloading", "Need attention", "Failed", "Done"]),
        ("Messages on/off", ["On", "Off"]),
    ],
)
async def test_some_buttons_ask_first(bot, button, answers) -> None:
    menu = MenuView(bot.actions)
    pressed = next(item for item in menu.children if item.label == button)
    interaction = make_interaction()
    await pressed.callback(interaction)
    view = interaction.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, ChoiceView)
    assert [item.label for item in view.children] == answers


async def test_an_answer_passes_its_filter_on(bot, mock_client) -> None:
    mock_client.list_jobs = AsyncMock(return_value=None)
    menu = MenuView(bot.actions)
    interaction = make_interaction()
    await menu.children[BUTTONS.index("Jobs")].callback(interaction)
    view = interaction.response.send_message.await_args.kwargs["view"]
    await view.children[2].callback(make_interaction())
    mock_client.list_jobs.assert_awaited_once_with(status="NEEDS_ATTENTION")
