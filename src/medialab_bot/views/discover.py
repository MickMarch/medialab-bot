"""/popular and /watchlist: pick a title, then Download or Auto-download.

Download hands off to the same scope pickers and torrent search as /search.
Auto-download is one tap with the defaults: a show's new episodes only, a movie's
home release, both at the default resolution. Every other control lives in the web UI.
"""

from collections.abc import Sequence

import discord
from medialab_contracts import (
    DEFAULT_FOLLOW_RESOLUTION,
    DiscoverItem,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieFollowRequest,
    WatchlistAddRequest,
    WatchlistItem,
    WatchlistKind,
)

from medialab_bot.client import OrchestratorClient
from medialab_bot.constants import (
    DISCORD_SELECT_MAX_OPTIONS,
    DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH,
    IN_LIBRARY_MARKER,
    PAUSED_MARKER,
)
from medialab_bot.embeds import display_title, title_embed, watchlist_marker
from medialab_bot.views.scope import prompt_show_scope
from medialab_bot.views.torrent import run_torrent_search

type ListedTitle = DiscoverItem | WatchlistItem

DOWNLOAD_LABEL = "Download"
FOLLOW_LABEL = "Auto-download"
UNFOLLOW_LABEL = "Stop auto-download"
_SEPARATOR = " - "
_VALUE_SEPARATOR = ":"
_LAST_SUBMITTED_PREFIX = "last "
_SELECTION_ERROR = "Something went wrong with your selection. Please try again."
_WATCHLIST_ERROR = "Could not update the watchlist right now. Please try again."
_ONE_TAP: dict[MediaType, FollowRequest | MovieFollowRequest] = {
    MediaType.SHOW: FollowRequest(
        start=FollowStart(mode=FollowStartMode.NEW_ONLY), resolution=DEFAULT_FOLLOW_RESOLUTION
    ),
    MediaType.MOVIE: MovieFollowRequest(),
}


def _rating(item: ListedTitle) -> str | None:
    return f"{item.vote_average:.1f}" if isinstance(item, DiscoverItem) else None


def _is_on_watchlist(item: ListedTitle) -> bool:
    return isinstance(item, WatchlistItem) or item.on_watchlist


def _is_paused(item: WatchlistItem) -> bool:
    state = item.follow or item.movie
    return item.kind is not WatchlistKind.FOLLOWING or (state is not None and state.paused)


def _value(item: ListedTitle) -> str:
    return f"{item.media_type.value}{_VALUE_SEPARATOR}{item.tmdb_id}"


def _watchlist_annotations(item: ListedTitle) -> list[str]:
    if isinstance(item, DiscoverItem):
        return [watchlist_marker(item.watchlist_kind)] if item.on_watchlist else []
    # Every /watchlist item downloads by itself; only a paused one is worth calling out.
    parts = [PAUSED_MARKER] if _is_paused(item) else []
    if item.follow is not None and item.follow.last_submitted:
        parts.append(f"{_LAST_SUBMITTED_PREFIX}{item.follow.last_submitted}")
    return parts


def _annotations(item: ListedTitle) -> list[str]:
    parts = []
    rating = _rating(item)
    if rating is not None:
        parts.append(rating)
    if item.in_library:
        parts.append(IN_LIBRARY_MARKER)
    parts.extend(_watchlist_annotations(item))
    return parts


def list_line(item: ListedTitle) -> str:
    """``Title (year) - rating``, plus the library and watchlist markers when they apply."""
    return _SEPARATOR.join([display_title(item.title, item.year), *_annotations(item)])


def _details(item: ListedTitle) -> str:
    return _SEPARATOR.join([item.media_type.value, *_annotations(item)])


class TitleActionView(discord.ui.View):
    """Download, and Auto-download or Stop auto-download, for one chosen title."""

    def __init__(
        self,
        client: OrchestratorClient,
        item: ListedTitle,
        results_per_resolution: int,
        on_watchlist: bool,
    ) -> None:
        super().__init__()
        self._client = client
        self._item = item
        self._results_per_resolution = results_per_resolution
        self._on_watchlist = on_watchlist
        self._is_changing = False

        self.download_button: discord.ui.Button = discord.ui.Button(
            label=DOWNLOAD_LABEL, style=discord.ButtonStyle.primary
        )
        self.download_button.callback = self._on_download
        self.add_item(self.download_button)

        self.follow_button: discord.ui.Button = discord.ui.Button()
        self.follow_button.callback = self._on_toggle_follow
        self.add_item(self.follow_button)

        self._render_buttons()

    def _render_buttons(self) -> None:
        if self._on_watchlist:
            self.follow_button.label = UNFOLLOW_LABEL
            self.follow_button.style = discord.ButtonStyle.danger
        else:
            self.follow_button.label = FOLLOW_LABEL
            self.follow_button.style = discord.ButtonStyle.success

    async def _on_download(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        item = self._item
        year = item.year or ""
        if item.media_type is MediaType.SHOW:
            await prompt_show_scope(
                interaction,
                self._client,
                title=item.title,
                year=year,
                tmdb_id=item.tmdb_id,
                results_per_resolution=self._results_per_resolution,
            )
            return
        await run_torrent_search(
            interaction,
            self._client,
            title=item.title,
            year=year,
            media_type=item.media_type,
            tmdb_id=item.tmdb_id,
            results_per_resolution=self._results_per_resolution,
        )

    async def _start(self) -> bool:
        item = self._item
        request = WatchlistAddRequest(
            title=item.title,
            year=item.year,
            poster_path=item.poster_path,
            overview=item.overview,
        )
        # The gateway starts only a title that is on the list.
        added = await self._client.add_to_watchlist(item.media_type, item.tmdb_id, request)
        if added is None:
            return False
        # The message may be old: what was started since keeps its options.
        if added.kind is WatchlistKind.FOLLOWING:
            return True
        started = await self._client.follow(
            item.media_type, item.tmdb_id, _ONE_TAP[item.media_type]
        )
        if started is None:
            await self._client.remove_from_watchlist(item.media_type, item.tmdb_id)
            return False
        return True

    async def _on_toggle_follow(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        # A second press while the first one runs would undo it.
        if self._is_changing:
            return
        self._is_changing = True
        try:
            await self._change(interaction, start=not self._on_watchlist)
        finally:
            self._is_changing = False

    async def _change(self, interaction: discord.Interaction, *, start: bool) -> None:
        item = self._item
        if start:
            ok = await self._start()
        else:
            ok = await self._client.remove_from_watchlist(item.media_type, item.tmdb_id)
        if not ok:
            await interaction.followup.send(_WATCHLIST_ERROR, ephemeral=True)
            return
        self._on_watchlist = start
        self._render_buttons()
        await interaction.edit_original_response(view=self)


class TitlePickView(discord.ui.View):
    """Select menu over a discover or watchlist list; the pick opens a TitleActionView."""

    def __init__(
        self,
        items: Sequence[ListedTitle],
        client: OrchestratorClient,
        max_results: int,
        results_per_resolution: int,
    ) -> None:
        super().__init__()
        self._client = client
        self._results_per_resolution = results_per_resolution
        self.titles = list(items)[: min(max_results, DISCORD_SELECT_MAX_OPTIONS)]
        self._by_value = {_value(item): item for item in self.titles}

        options = [
            discord.SelectOption(
                label=display_title(item.title, item.year)[:DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH],
                value=value,
                description=_details(item)[:DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH],
            )
            for value, item in self._by_value.items()
        ]
        self.select = discord.ui.Select(placeholder="Choose a title...", options=options)
        self.select.callback = self._on_select
        self.add_item(self.select)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        try:
            item = self._by_value[interaction.data["values"][0]]
        except (KeyError, IndexError, TypeError):
            await interaction.response.send_message(_SELECTION_ERROR, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        footer = IN_LIBRARY_MARKER.capitalize() if item.in_library else None
        embed = title_embed(
            item.title,
            item.year,
            overview=item.overview,
            poster_path=item.poster_path,
            footer=footer,
        )
        view = TitleActionView(
            self._client,
            item,
            results_per_resolution=self._results_per_resolution,
            on_watchlist=_is_on_watchlist(item),
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
