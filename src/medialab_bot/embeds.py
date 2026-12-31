from collections.abc import Sequence

import discord
from medialab_contracts import FollowLevel, PosterSize, poster_url

from medialab_bot.constants import (
    DISCORD_EMBED_MAX_DESCRIPTION_LENGTH,
    DISCORD_EMBED_MAX_FIELD_LENGTH,
    DISCORD_EMBED_MAX_FIELDS,
    DISCORD_EMBED_MAX_LENGTH,
    DISCORD_EMBED_MAX_TITLE_LENGTH,
    FOLLOW_MARKERS,
)
from medialab_bot.format import as_text, format_progress, shorten
from medialab_bot.schemas.jobs import JobView
from medialab_bot.schemas.system import DiskUsageResponse
from medialab_bot.schemas.transfers import MergedTransfersResponse

_BYTES_PER_KB = 1024
_ROOM_FOR_THE_NOTE = 100


def _add_all(embed: discord.Embed, fields: Sequence[tuple[str, str]], noun: str) -> None:
    """As many as Discord takes; it refuses an embed that is too large outright."""
    for name, value in fields[:DISCORD_EMBED_MAX_FIELDS]:
        name = name[:DISCORD_EMBED_MAX_TITLE_LENGTH]
        value = value[:DISCORD_EMBED_MAX_FIELD_LENGTH]
        if len(embed) + len(name) + len(value) > DISCORD_EMBED_MAX_LENGTH - _ROOM_FOR_THE_NOTE:
            break
        embed.add_field(name=name, value=value, inline=False)
    _cap_note(embed, len(fields), noun)


def _cap_note(embed: discord.Embed, total: int, noun: str) -> None:
    shown = len(embed.fields)
    if total > shown:
        embed.set_footer(text=f"Showing {shown} of {total} {noun}; {total - shown} more not shown.")


def transfers_embed(response: MergedTransfersResponse) -> discord.Embed:
    embed = discord.Embed(title="Active Transfers", color=discord.Color.green())
    fields = []
    for t in response.transfers.data:
        dl = t.download_speed // _BYTES_PER_KB
        ul = t.upload_speed // _BYTES_PER_KB
        value = (
            f"{t.progress * 100:.1f}% | {t.state} | "
            f"DL {dl} KB/s | UL {ul} KB/s | ETA {t.eta_seconds}s"
        )
        fields.append((t.name, value))
    _add_all(embed, fields, "transfers")
    return embed


def jobs_embed(jobs: Sequence[JobView]) -> discord.Embed:
    embed = discord.Embed(title="Pipeline Jobs", color=discord.Color.gold())
    fields = []
    for job in jobs:
        parts = [job.resolved_title or job.release_name or job.torrent_hash or job.id]
        if job.season is not None:
            parts.append(f"season {job.season}")
        if job.episode is not None:
            parts.append(f"episode {job.episode}")
        line = f"**{job.status}**"
        if job.last_error:
            line += f" - {as_text(shorten(job.last_error))}"
        if job.progress is not None:
            line += f"\n{format_progress(job.progress.progress, job.progress.eta_seconds)}"
        name = f"{', '.join(parts)} ({job.media_type.value})"
        fields.append((name, f"{line}\nhash `{job.torrent_hash}`"))
    _add_all(embed, fields, "jobs")
    return embed


def storage_embed(response: DiskUsageResponse) -> discord.Embed:
    embed = discord.Embed(title="Storage", color=discord.Color.blue())
    embed.add_field(name="Path", value=response.path, inline=False)
    embed.add_field(name="Total", value=f"{response.total_gb:.1f} GB", inline=True)
    embed.add_field(
        name="Used",
        value=f"{response.used_gb:.1f} GB ({response.used_percent:.1f}%)",
        inline=True,
    )
    embed.add_field(name="Free", value=f"{response.free_gb:.1f} GB", inline=True)
    return embed


def display_title(title: str, year: str | None, country: str | None = None) -> str:
    """``The Office (UK, 2001)``; the country is only known when another shares the name."""
    origin = ", ".join(part for part in (country, year) if part)
    return f"{title} ({origin})" if origin else title


def follow_marker(level: FollowLevel | None) -> str:
    """A title the gateway lists without saying its level downloads nothing by itself."""
    return FOLLOW_MARKERS[level or FollowLevel.UPDATES]


def title_embed(
    title: str,
    year: str | None,
    *,
    overview: str = "",
    poster_path: str | None = None,
    footer: str | None = None,
) -> discord.Embed:
    """One title's card; the poster is a thumbnail only when TMDB has one."""
    embed = discord.Embed(
        title=display_title(title, year)[:DISCORD_EMBED_MAX_TITLE_LENGTH],
        description=as_text(overview)[:DISCORD_EMBED_MAX_DESCRIPTION_LENGTH] or None,
        color=discord.Color.teal(),
    )
    thumbnail = poster_url(poster_path, PosterSize.THUMBNAIL)
    if thumbnail is not None:
        embed.set_thumbnail(url=thumbnail)
    if footer:
        embed.set_footer(text=footer)
    return embed


def title_list_embed(
    heading: str, lines: Sequence[str], *, cut_note: str | None = None
) -> discord.Embed:
    """As many whole lines as Discord takes; ``cut_note`` where a line is not one title."""
    shown: list[str] = []
    room = DISCORD_EMBED_MAX_DESCRIPTION_LENGTH
    for line in lines:
        room -= len(line) + 1
        if room < 0:
            break
        shown.append(line)
    embed = discord.Embed(
        title=heading[:DISCORD_EMBED_MAX_TITLE_LENGTH],
        description="\n".join(shown),
        color=discord.Color.teal(),
    )
    if len(shown) < len(lines):
        embed.set_footer(text=cut_note or f"{len(lines) - len(shown)} more not shown.")
    return embed
