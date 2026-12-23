import discord
from medialab_contracts import ExistingCopy, MediaType

from medialab_bot.client import OrchestratorClient
from medialab_bot.constants import (
    COPY_IN_LIBRARY_CODE,
    DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH,
    RETRYABLE_ERROR_CODES,
)
from medialab_bot.format import format_size
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.torrents import TorrentResult


def torrent_query(title: str, year: str, media_type: MediaType) -> str:
    # Movie release names carry the year; show release names do not, so a show
    # query is the bare title (the season/episode scope refines it downstream).
    return title if media_type is MediaType.SHOW else f"{title} {year}"


async def run_torrent_search(
    interaction: discord.Interaction,
    client: OrchestratorClient,
    *,
    title: str,
    year: str,
    media_type: MediaType,
    tmdb_id: int,
    results_per_resolution: int,
    season: int | None = None,
    episode: int | None = None,
    typed_query: str | None = None,
) -> None:
    """Runs a scoped torrent search and edits the response with the torrent picker.

    Shared by the movie path (no season/episode) and the TV scope pickers. The
    interaction must already be deferred by the caller.
    """
    await interaction.edit_original_response(
        content=f"Searching for torrents matching **{title} ({year})**...",
        view=None,
    )
    query = torrent_query(title, year, media_type)
    # TMDB's canonical title and release names can differ ("Lee Cronin's The
    # Mummy" vs "The Mummy 2026"); what the user typed is searched as well.
    typed = (typed_query or "").strip()
    alt_query = torrent_query(typed, year, media_type) if typed else None
    response = await client.search_torrents(
        query, media_type, season=season, episode=episode, alt_query=alt_query
    )

    if response is None or not response.data:
        await interaction.edit_original_response(
            content="No torrents found for that scope. Try a different search.",
        )
        return

    try:
        view = TorrentSelectMenu(
            response.data,
            client,
            results_per_resolution,
            media_type=media_type,
            tmdb_id=tmdb_id,
            season=season,
            episode=episode,
        )
    except ValueError:
        await interaction.edit_original_response(
            content="No valid torrents found for that scope. Try a different search.",
        )
        return

    await interaction.edit_original_response(
        content=f"Torrents for **{title} ({year})**:",
        view=view,
    )


_DESCRIPTION_SEPARATOR = " · "


_MULTI_AUDIO_TAG = "MULTi"
_LANGUAGE_JOINER = "/"


def option_description(result: TorrentResult) -> str:
    """What a user weighs when picking: seeders, size, and any audio-language tag."""
    parts = [f"{result.seeders} seeders", format_size(result.file_size)]
    if result.languages:
        parts.append(_LANGUAGE_JOINER.join(lang.upper() for lang in result.languages))
    if result.multi_audio:
        parts.append(_MULTI_AUDIO_TAG)
    return _DESCRIPTION_SEPARATOR.join(parts)


DOWNLOAD_FAILED_MESSAGE = "Download request failed. Please try again."
VPN_NOT_BOUND_MESSAGE = (
    "Download refused: the VPN is not bound, so torrent-downloader will not start "
    "anything until it is. Check the VPN and try again."
)


KEEP_BOTH_LABEL = "Keep both"
REPLACE_LABEL = "Replace"


class CopyChoiceView(discord.ui.View):
    """The movie is in the library already: keep both, or replace the old copy."""

    def __init__(self, menu: "TorrentSelectMenu", result: TorrentResult) -> None:
        super().__init__()
        self._menu = menu
        self._result = result

    async def _answer(self, interaction: discord.Interaction, existing: ExistingCopy) -> None:
        # One answer per question: a second press would start a second download.
        self.stop()
        await interaction.response.edit_message(view=None)
        await self._menu.submit(interaction, self._result, existing)

    @discord.ui.button(label=KEEP_BOTH_LABEL, style=discord.ButtonStyle.primary)
    async def keep(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._answer(interaction, ExistingCopy.KEEP)

    @discord.ui.button(label=REPLACE_LABEL, style=discord.ButtonStyle.danger)
    async def replace(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._answer(interaction, ExistingCopy.REPLACE)


class TorrentSelectMenu(discord.ui.View):
    def __init__(
        self,
        groups: dict[str, list[TorrentResult]],
        client: OrchestratorClient,
        results_per_resolution: int,
        media_type: MediaType,
        tmdb_id: int,
        season: int | None = None,
        episode: int | None = None,
    ) -> None:
        super().__init__()
        self._client = client
        # Threaded from the TMDB pick: the gateway requires both at download.
        self._media_type = media_type
        self._tmdb_id = tmdb_id
        # The scope the torrent search ran with, recorded on the job.
        self._season = season
        self._episode = episode
        self._indexed: dict[str, TorrentResult] = {}

        options: list[discord.SelectOption] = []
        for resolution, results in groups.items():
            top = sorted(results, key=lambda r: r.seeders, reverse=True)[:results_per_resolution]
            for i, result in enumerate(top):
                key = f"{resolution}:{i}"
                self._indexed[key] = result
                label = f"{resolution} - {result.file_name}"[
                    :DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH
                ]
                description = option_description(result)[:DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH]
                options.append(
                    discord.SelectOption(label=label, value=key, description=description)
                )

        if not options:
            raise ValueError("TorrentSelectMenu requires at least one result")

        self.select = discord.ui.Select(placeholder="Choose a torrent...", options=options)
        self.select.callback = self._on_select
        self.add_item(self.select)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        try:
            key = interaction.data["values"][0]
            result = self._indexed[key]
        except (KeyError, IndexError, ValueError):
            await interaction.response.send_message(
                "Something went wrong with your selection. Please try again.",
                ephemeral=True,
            )
            return

        # A result carries either a magnet or an http .torrent URL; the gateway
        # (and torrent-downloader) handle both. Reject only an empty/garbage link.
        if not (result.file_url.startswith("magnet:") or result.file_url.startswith("http")):
            await interaction.response.send_message(
                "Invalid torrent link. Please try a different result.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        await self.submit(interaction, result)

    async def submit(
        self,
        interaction: discord.Interaction,
        result: TorrentResult,
        existing: ExistingCopy = ExistingCopy.ASK,
    ) -> None:
        response = await self._client.download(
            result.file_url,
            self._media_type,
            self._tmdb_id,
            result.file_name,
            season=self._season,
            episode=self._episode,
            existing=existing,
        )
        if isinstance(response, GatewayError) and response.code == COPY_IN_LIBRARY_CODE:
            await interaction.followup.send(
                response.detail, view=CopyChoiceView(self, result), ephemeral=True
            )
            return
        if not isinstance(response, DownloadResponse):
            await interaction.followup.send(await self._failure_message(response), ephemeral=True)
            return

        await interaction.followup.send(
            f"Download started: **{result.file_name}**\n"
            f"Track it with `/jobs` (job `{response.job.id}`).",
            ephemeral=True,
        )

    async def _failure_message(self, refusal: GatewayError | None) -> str:
        """Why a download was refused, when the gateway can say. A retryable
        refusal carries its own detail. Otherwise an unbound VPN is the one
        cause worth naming, since the downloader refuses every download until
        it is bound again."""
        if refusal is not None and refusal.code in RETRYABLE_ERROR_CODES:
            return refusal.detail
        health = await self._client.health()
        if health is not None and not health.vpn_interface_bound:
            return VPN_NOT_BOUND_MESSAGE
        return DOWNLOAD_FAILED_MESSAGE
