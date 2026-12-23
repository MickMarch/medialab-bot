"""Downloads under way, space, messages, and where the web page is."""

import re
from functools import partial

import discord

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.embeds import storage_embed, transfers_embed
from medialab_bot.views.base import ActButton, ActView, Reply

ON_MESSAGE = "Messages are on. You will get one here when new media is ready."
OFF_MESSAGE = "Messages are off."
NOT_CHANGED_MESSAGE = "medialab did not answer, so nothing was changed. Try again soon."
NOTHING_DOWNLOADING_MESSAGE = "Nothing is downloading."
NO_ADDRESS_MESSAGE = (
    "The address of the web page is not set. It goes in Settings on that page, under `web_address`."
)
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
        response = await self._client.get_transfers()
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
        home, so the owner writes it down once in Settings."""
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
            await reply.say(_ADDRESS_TEXT.format(address=address))
        else:
            await reply.say(NO_ADDRESS_MESSAGE)
