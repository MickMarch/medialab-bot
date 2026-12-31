"""Downloads under way, space, messages, and where the web page is."""

import logging
import re
from functools import partial

import discord

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.client import RefusedError
from medialab_bot.embeds import storage_embed, transfers_embed
from medialab_bot.home_address import is_home_address
from medialab_bot.views.base import ActButton, ActView, Reply
from medialab_bot.views.form import Form, FormButton

logger = logging.getLogger(__name__)

ON_MESSAGE = "Messages are on. You will get one here when new media is ready."
OFF_MESSAGE = "Messages are off."
NOT_CHANGED_MESSAGE = "medialab did not answer, so nothing was changed. Try again soon."
NOTHING_DOWNLOADING_MESSAGE = "Nothing is downloading."
_RESERVE_TEXT = (
    "It is the address of the computer medialab runs on, such as `192.168.1.20`. Reserve it in "
    "your router (DHCP reservation), so that it stays the same."
)
NO_ADDRESS_MESSAGE = f"The address of the web page is not set. {_RESERVE_TEXT}"
NOT_AT_HOME_MESSAGE = (
    f"That is not an address at home, so nothing was changed. {_RESERVE_TEXT} "
    "Another address can only be set on the web page, in Settings."
)
NOT_SAVED_MESSAGE = (
    "medialab did not answer, or did not take that address. Write `link` to see what is set, "
    "and try again with one like `192.168.1.20`."
)
_CHANGE_QUESTION = "Give everyone `{address}` as the address of the web page?"
_CHANGE_LABEL = "Change address"
_ADDRESS_MAX_LENGTH = 100
_STOP_SEEDING_QUESTION = (
    "Stop sharing every finished download? Downloads under way go on, and no file is touched."
)
_ADDRESS_TEXT = "{address}\nIt works at home, on the same Wi-Fi as the computer."
_GATEWAY_SERVICE = "medialab-orchestrator"
WEB_ADDRESS_SETTING = "web_address"
_WEB_ADDRESS = re.compile(r"(?:https?://)?[\w.-]+(?::\d+)?(?:/[\w./~%-]*)?")
_WITHOUT_SCHEME = "http://"


class StatusActions(Part):
    async def transfers(self, reply: Reply) -> None:
        try:
            response = await self._client.get_transfers()
        except RefusedError:
            # The list is for admins; what was added says how far it is, too.
            await self._actions.watchlist.show_all(reply)
            return
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
        elif not response.transfers.data:
            await reply.say(NOTHING_DOWNLOADING_MESSAGE)
        else:
            await reply.say(embed=transfers_embed(response))

    async def storage(self, reply: Reply) -> None:
        response = await self._client.get_storage()
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
        else:
            await reply.say(embed=storage_embed(response))

    async def ask_stop_seeding(self, reply: Reply) -> None:
        await reply.say(
            _STOP_SEEDING_QUESTION,
            view=ActView(
                ActButton(
                    "Stop seeding",
                    self.stop_seeding,
                    once=True,
                    style=discord.ButtonStyle.primary,
                )
            ),
        )

    async def stop_seeding(self, reply: Reply) -> None:
        """Only a button leads here."""
        response = await self._client.stop_seeding()
        await reply.say(NOT_CHANGED_MESSAGE if response is None else response.message)

    async def ask_messages(self, reply: Reply) -> None:
        await reply.say(
            "Get a message here when new media is ready?",
            view=ActView(
                ActButton("On", partial(self.messages, on=True)),
                ActButton("Off", partial(self.messages, on=False)),
            ),
        )

    async def messages(self, reply: Reply, *, on: bool) -> None:
        change = self._client.turn_notices_on if on else self._client.turn_notices_off
        if await change(reply.user_id):
            await reply.say(ON_MESSAGE if on else OFF_MESSAGE)
        else:
            await reply.say(NOT_CHANGED_MESSAGE)

    async def website(self, reply: Reply) -> None:
        """The bot runs in a container and cannot see the computer's address at
        home, so someone tells medialab once."""
        suite = await self._client.get_settings()
        if suite is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        address = next(
            (
                str(setting.value).strip()
                for setting in suite.services.get(_GATEWAY_SERVICE, [])
                if setting.key == WEB_ADDRESS_SETTING
            ),
            "",
        )
        if _WEB_ADDRESS.fullmatch(address):
            if "://" not in address:
                address = f"{_WITHOUT_SCHEME}{address}"
            text = _ADDRESS_TEXT.format(address=address)
        else:
            text = NO_ADDRESS_MESSAGE
        await reply.say(text, view=self._change_button(address))

    def _change_button(self, address: str = "") -> ActView:
        return ActView(FormButton(_CHANGE_LABEL, partial(self._address_form, address)))

    def _address_form(self, address: str) -> Form:
        line: discord.ui.TextInput = discord.ui.TextInput(
            label="Address of this computer at home",
            placeholder="192.168.1.20",
            default=address[:_ADDRESS_MAX_LENGTH],
            max_length=_ADDRESS_MAX_LENGTH,
        )
        return Form("Address of the web page", self._save_address, line)

    async def ask_new_address(self, reply: Reply, address: str | None) -> None:
        """Written, so it asks first. Without an address it offers the form."""
        if address is None:
            await self.website(reply)
        elif not is_home_address(address):
            await reply.say(NOT_AT_HOME_MESSAGE, view=self._change_button())
        else:
            save = partial(self._save_address, address=address)
            await reply.say(
                _CHANGE_QUESTION.format(address=address),
                view=ActView(ActButton("Save", save, once=True, style=discord.ButtonStyle.primary)),
            )

    async def _save_address(self, reply: Reply, address: str) -> None:
        """Only a button or the form leads here."""
        if not is_home_address(address):
            await reply.say(NOT_AT_HOME_MESSAGE, view=self._change_button())
            return
        saved = await self._client.set_setting(
            _GATEWAY_SERVICE, WEB_ADDRESS_SETTING, address.strip()
        )
        if saved is None:
            await reply.say(NOT_SAVED_MESSAGE, view=self._change_button())
            return
        logger.info("%s changed the address of the web page", reply.user_id)
        await reply.say(f"Saved. {_ADDRESS_TEXT.format(address=saved.value)}")
