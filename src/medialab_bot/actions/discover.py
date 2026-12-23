import asyncio
from collections.abc import Sequence

import discord
from medialab_contracts import Genre, MediaType

from medialab_bot.client import OrchestratorClient
from medialab_bot.config import AppConfig
from medialab_bot.constants import DISCORD_SELECT_MAX_OPTIONS
from medialab_bot.embeds import title_list_embed
from medialab_bot.views.discover import ListedTitle, TitlePickView, list_line

_TYPE_LABELS = {MediaType.MOVIE: "Movies", MediaType.SHOW: "Shows"}
_UNAVAILABLE = "Could not reach the title catalogue right now. Please try again in a moment."
_WATCHLIST_UNAVAILABLE = "Could not load the watchlist right now. Please try again in a moment."
_NO_TITLES = "No titles found for that choice."
_EMPTY_WATCHLIST = (
    "The watchlist is empty. Pick a title under Popular in the menu and press Auto-download."
)
_WATCHLIST_HEADING = "Watchlist"


class DiscoverActions:
    def __init__(self, client: OrchestratorClient, config: AppConfig) -> None:
        self._client = client
        self._config = config

    def _pick_view(self, items: Sequence[ListedTitle]) -> TitlePickView:
        return TitlePickView(
            items,
            self._client,
            max_results=self._config.select_max_results,
            results_per_resolution=self._config.torrent_results_per_resolution,
        )

    async def _send_list(
        self,
        interaction: discord.Interaction,
        heading: str,
        items: Sequence[ListedTitle],
        extra: discord.ui.Item | None = None,
    ) -> None:
        view = self._pick_view(items)
        if extra is not None:
            view.add_item(extra)
        embed = title_list_embed(heading, [list_line(item) for item in view.titles])
        await interaction.followup.send(embed=embed, view=view)

    async def popular(
        self,
        interaction: discord.Interaction,
        media_type: MediaType,
        genre: Genre | None = None,
    ) -> None:
        await interaction.response.defer()
        response, genres = await asyncio.gather(
            self._client.discover(media_type, genre=genre.id if genre else None),
            self._client.discover_genres(media_type),
        )
        if response is None:
            await interaction.followup.send(_UNAVAILABLE)
            return
        if not response.items:
            await interaction.followup.send(_NO_TITLES)
            return
        heading = f"Popular {_TYPE_LABELS[media_type].lower()}"
        if genre is not None:
            heading = f"{heading}: {genre.name}"
        select = GenreSelect(self, media_type, genres.genres) if genres and genres.genres else None
        await self._send_list(interaction, heading, response.items, select)

    async def watchlist(
        self, interaction: discord.Interaction, media_type: MediaType | None = None
    ) -> None:
        await interaction.response.defer()
        response = await self._client.list_watchlist(media_type=media_type)
        if response is None:
            await interaction.followup.send(_WATCHLIST_UNAVAILABLE)
            return
        if not response.items:
            await interaction.followup.send(_EMPTY_WATCHLIST)
            return
        heading = (
            _WATCHLIST_HEADING
            if media_type is None
            else f"{_WATCHLIST_HEADING}: {_TYPE_LABELS[media_type]}"
        )
        await self._send_list(interaction, heading, response.items)


class GenreSelect(discord.ui.Select):
    """Narrows the popular list to one genre."""

    def __init__(
        self, actions: DiscoverActions, media_type: MediaType, genres: Sequence[Genre]
    ) -> None:
        self._actions = actions
        self._media_type = media_type
        self._genres = {str(genre.id): genre for genre in genres[:DISCORD_SELECT_MAX_OPTIONS]}
        super().__init__(
            placeholder="Only one genre...",
            options=[
                discord.SelectOption(label=genre.name, value=value)
                for value, genre in self._genres.items()
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await self._actions.popular(interaction, self._media_type, self._genres[self.values[0]])
