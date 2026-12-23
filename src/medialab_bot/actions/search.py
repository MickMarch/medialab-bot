from collections.abc import Callable

import discord

from medialab_bot.client import OrchestratorClient
from medialab_bot.config import AppConfig
from medialab_bot.views.tmdb import TmdbSelectMenu

NO_RESULTS_MESSAGE = "No results found. Try a different title."
NO_ANSWER_MESSAGE = "medialab does not answer right now. Try again in a moment."


class SearchActions:
    def __init__(
        self,
        client: OrchestratorClient,
        config: AppConfig,
        menu_button: Callable[[], discord.ui.Button],
    ) -> None:
        self._client = client
        self._config = config
        self._menu_button = menu_button

    async def search(self, channel: discord.abc.Messageable, query: str) -> None:
        shown = discord.utils.escape_markdown(query)
        message = await channel.send(f"Searching for **{shown}**...")
        response = await self._client.search_tmdb(query)

        if response is None:
            await message.edit(content=NO_ANSWER_MESSAGE)
            return
        if not response.data:
            await message.edit(content=NO_RESULTS_MESSAGE)
            return

        view = TmdbSelectMenu(
            response.data,
            self._client,
            max_results=self._config.select_max_results,
            results_per_resolution=self._config.torrent_results_per_resolution,
            typed_query=query,
        )
        view.add_item(self._menu_button())
        await message.edit(content=f"Results for **{shown}**:", view=view)
