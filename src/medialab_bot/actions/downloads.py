"""Add to Library picks the best version by itself; Choose a version shows the list. Both end
at the gateway, which may ask about a copy that is in the library already."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial

import discord
from medialab_contracts import (
    BestDownloadRequest,
    BestDownloadResult,
    DownloadOffer,
    ExistingCopy,
    FollowStart,
    FollowStartMode,
    MediaType,
)

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.constants import (
    ADD_LABEL,
    CHOOSE_LABEL,
    COPY_IN_LIBRARY_CODE,
    RUNNING_JOB_STATUSES,
    SHOWN_ERROR_CODES,
)
from medialab_bot.format import as_text, format_size
from medialab_bot.releases import movie_buttons
from medialab_bot.schemas.downloads import DownloadResponse
from medialab_bot.schemas.errors import GatewayError
from medialab_bot.schemas.torrents import TorrentResult
from medialab_bot.titles import Title
from medialab_bot.views.base import ActButton, ActView, Option, Reply

DOWNLOAD_FAILED_MESSAGE = "That did not work, nothing was added. Please try again."
VPN_NOT_BOUND_MESSAGE = (
    "Nothing was added: the VPN is not bound, so medialab will not download "
    "anything until it is. Check the VPN and try again."
)
BEING_ADDED_TEXT = "**{name}** is being added already."
NOTHING_GOOD_TEXT = "**{name}**: there is no good copy right now."
NOT_OUT_YET_TEXT = (
    "**{name}** is not out at home yet. Anything found now is a cinema recording or a fake."
)
_FOLLOW_IT_TEXT = " Add it, and it arrives once it is out."
WAITS_FOR_ADMIN_MESSAGE = (
    "**{name}** is more than can be added without asking. It is on the list of an admin now, "
    "and comes by itself once they agree."
)
KEEP_BOTH_LABEL = "Keep both"
REPLACE_LABEL = "Replace"
ADD_WHEN_FOUND_LABEL = "Add it when a good copy appears"
NEW_EPISODES_LABEL = "New episodes from now on"
_NO_VERSIONS_TEXT = "No versions found of **{name}**."
_OTHER_TITLES_NOTE = "\nNone of them is certain to be this title, so read the names."
_NO_SUCH_RESOLUTION_NOTE = "\nNothing in {resolution}, so these are the others."
_LINK_PREFIXES = ("magnet:", "http")
_MULTI_AUDIO_TAG = "MULTi"


@dataclass(frozen=True)
class Release:
    """One torrent to start, and what it is a download of."""

    title: Title
    name: str
    source_url: str
    redo_job_id: str | None = None
    """Set when it replaces what this job downloaded."""


type _Again = Callable[[Reply, ExistingCopy], Awaitable[None]]


def torrent_query(title: str, year: str | None, media_type: MediaType) -> str:
    # Movie release names carry the year; show release names do not, so a show
    # query is the bare title (the season and episode refine it downstream).
    return f"{title} {year}" if year and media_type is MediaType.MOVIE else title


def torrent_details(result: TorrentResult) -> str:
    """What a user weighs when picking: seeders, size, and any audio-language tag."""
    parts = [f"{result.seeders} seeders", format_size(result.file_size)]
    if result.languages:
        parts.append("/".join(lang.upper() for lang in result.languages))
    if result.multi_audio:
        parts.append(_MULTI_AUDIO_TAG)
    return " · ".join(parts)


class DownloadActions(Part):
    async def one_tap(self, reply: Reply, title: Title) -> None:
        """Only a button leads here. A show asks for the season first, and that
        answer can be written, so it ends in a button too."""
        if title.is_show and title.season is None:
            await self.confirm(reply, title)
            return
        reply.talk.title = title
        await self.start(reply, title=title)

    async def add(self, reply: Reply, title: Title) -> None:
        """ "Add dune": shows what would be added. One season or episode, or a movie
        that is out, is fetched now; anything else has options."""
        if title.season is not None and title.resolution is not None and title.start is None:
            # "Season 2 in 4k": the versions there are of it.
            await self.choose(reply, title)
            return
        has_options = title.start is not None or title.resolution is not None
        if title.is_show:
            is_now = title.season is not None and not has_options
        else:
            is_now = not has_options and not title.is_downloaded_automatically
            if is_now and not title.in_library and title.tmdb_id is not None:
                release = await self._client.movie_release(title.tmdb_id)
                is_now = movie_buttons(release, title.year).one_tap
        await (self.confirm if is_now else self._actions.watchlist.add)(reply, title)

    async def is_being_added(self, title: Title) -> bool:
        """Whether a download that runs already brings all of this."""
        if title.tmdb_id is None:
            return False
        response = await self._client.title_jobs(title.media_type, title.tmdb_id)
        return response is not None and any(
            job.status in RUNNING_JOB_STATUSES
            and job.season in (None, title.season)
            and job.episode in (None, title.episode)
            for job in response.jobs
        )

    async def _say_being_added(self, reply: Reply, title: Title) -> bool:
        is_running = await self.is_being_added(title)
        if is_running:
            await reply.say(BEING_ADDED_TEXT.format(name=as_text(title.name)))
        return is_running

    async def confirm(self, reply: Reply, title: Title) -> None:
        """What would be added, with the button that does it."""
        if title.tmdb_id is None:
            await reply.say(DOWNLOAD_FAILED_MESSAGE)
            return
        reply.talk.title = title
        if title.is_show and title.season is None:
            await self._actions.episodes.pick_season(
                reply, title, self.confirm, last=self._new_episodes(title)
            )
            return
        if await self._say_being_added(reply, title):
            return
        buttons = [
            ActButton(
                ADD_LABEL,
                partial(self.start, title=title),
                once=True,
                style=discord.ButtonStyle.primary,
            ),
            ActButton(CHOOSE_LABEL, partial(self._choose, title=title)),
        ]
        if title.is_show and title.episode is None:
            buttons.append(ActButton("One episode", partial(self._one_episode, title=title)))
        await reply.say(
            f"Add **{as_text(title.name)}** to the library, the best version there is?",
            view=ActView(*buttons),
        )

    def _new_episodes(self, title: Title) -> list[Option]:
        """Offered where the season is chosen. It shows the options, so
        writing its number starts nothing."""
        if title.is_followed:
            return []
        start = FollowStart(mode=FollowStartMode.NEW_ONLY)
        act = partial(self._follow_from, title=replace(title, episode=None, start=start))
        return [Option(NEW_EPISODES_LABEL, act=act)]

    async def _follow_from(self, reply: Reply, *, title: Title) -> None:
        await self._actions.watchlist.options(reply, title)

    @staticmethod
    def _can_wait_for(title: Title) -> bool:
        """A new movie may appear later. One in the library has its download."""
        is_covered = title.is_show or title.in_library or title.is_downloaded_automatically
        return not is_covered and title.tmdb_id is not None

    def _nothing_found_view(self, title: Title, *buttons: ActButton) -> ActView:
        """With adding it later, for a movie that can be waited for."""
        if not self._can_wait_for(title):
            return ActView(*buttons)
        later = ActButton(
            ADD_WHEN_FOUND_LABEL,
            partial(self._add_later, title=title),
            once=True,
            style=discord.ButtonStyle.success,
        )
        return ActView(later, *buttons)

    async def _add_later(self, reply: Reply, *, title: Title) -> None:
        await self._actions.watchlist.add_now(reply, title)

    async def _one_episode(self, reply: Reply, *, title: Title) -> None:
        await self._actions.episodes.pick_episode(reply, title, self.confirm)

    async def start(
        self, reply: Reply, *, title: Title, existing: ExistingCopy = ExistingCopy.ASK
    ) -> None:
        """Only a button leads here."""
        if title.tmdb_id is None:
            await reply.say(DOWNLOAD_FAILED_MESSAGE)
            return
        # The message with the button may be old.
        if existing is ExistingCopy.ASK and await self._say_being_added(reply, title):
            return
        await reply.busy(f"Looking for the best version of **{as_text(title.name)}**...")
        result = await self._client.download_best(
            BestDownloadRequest(
                media_type=title.media_type,
                tmdb_id=title.tmdb_id,
                title=title.title,
                year=int(title.year) if title.year and title.year.isdecimal() else None,
                season=title.season,
                episode=title.episode,
                existing=existing,
            )
        )
        if isinstance(result, GatewayError) and result.code == COPY_IN_LIBRARY_CODE:
            await self._ask_about_copy(
                reply,
                result.detail,
                lambda reply, answer: self.start(reply, title=title, existing=answer),
            )
        elif not isinstance(result, BestDownloadResult):
            await reply.say(await self._why_not(result))
        elif result.waits_for_admin:
            await reply.say(WAITS_FOR_ADMIN_MESSAGE.format(name=as_text(title.name)))
        elif result.job_id is not None:
            await self._say_started(reply, title)
        elif result.offer is not None:
            await self._offer_lower(reply, title, result.resolution, result.offer, existing)
        else:
            text = NOT_OUT_YET_TEXT if result.not_out_yet else NOTHING_GOOD_TEXT
            if result.not_out_yet and self._can_wait_for(title):
                text += _FOLLOW_IT_TEXT
            await reply.say(
                text.format(name=as_text(title.name)),
                view=self._nothing_found_view(
                    title, ActButton(CHOOSE_LABEL, partial(self._choose, title=title))
                ),
            )

    async def _offer_lower(
        self,
        reply: Reply,
        title: Title,
        looked_for: str,
        offer: DownloadOffer,
        existing: ExistingCopy,
    ) -> None:
        release = Release(title, offer.release_name, offer.source_url)
        replaces = (
            "\nIt replaces the copy in the library, once it is in."
            if existing is ExistingCopy.REPLACE
            else ""
        )
        await reply.say(
            f"No {looked_for} found. The best is **{offer.resolution}**: "
            f"{as_text(offer.release_name)}, {format_size(offer.size_bytes)}.{replaces}",
            view=ActView(
                ActButton(
                    f"Add {offer.resolution}",
                    partial(self.submit, release=release, existing=existing),
                    once=True,
                    style=discord.ButtonStyle.primary,
                ),
                ActButton(CHOOSE_LABEL, partial(self._choose, title=title)),
            ),
        )

    @staticmethod
    async def _ask_about_copy(reply: Reply, detail: str, again: _Again) -> None:
        """The movie is in the library already: keep both, or replace the old copy."""

        def answer(existing: ExistingCopy) -> Callable[[Reply], Awaitable[None]]:
            return lambda reply: again(reply, existing)

        await reply.say(
            detail,
            view=ActView(
                ActButton(
                    KEEP_BOTH_LABEL,
                    answer(ExistingCopy.KEEP),
                    once=True,
                    style=discord.ButtonStyle.primary,
                ),
                ActButton(
                    REPLACE_LABEL,
                    answer(ExistingCopy.REPLACE),
                    once=True,
                    style=discord.ButtonStyle.danger,
                ),
            ),
        )

    async def choose(self, reply: Reply, title: Title) -> None:
        """The list of versions; for a show, first of what."""
        reply.talk.title = title
        if title.is_show and title.season is None:
            whole = Option(
                "Whole series", act=partial(self._choose, title=replace(title, episode=None))
            )
            await self._actions.episodes.pick_season(
                reply, title, self.choose, last=(whole, *self._new_episodes(title))
            )
            return
        await self._choose(reply, title=title)

    async def _choose(self, reply: Reply, *, title: Title) -> None:
        await self.versions(reply, title)

    async def versions(
        self, reply: Reply, title: Title, *, redo_job_id: str | None = None, note: str = ""
    ) -> None:
        await reply.busy(f"Searching for versions of **{as_text(title.name)}**...")
        typed = title.typed
        response = await self._client.search_torrents(
            torrent_query(title.title, title.year, title.media_type),
            title.media_type,
            season=title.season,
            episode=title.episode,
            # Release names can use another title than TMDB ("Lee Cronin's The
            # Mummy" and "The Mummy 2026"), so what was written is searched too.
            alt_query=torrent_query(typed, title.year, title.media_type) if typed else None,
        )
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        found = {
            resolution: [r for r in results if r.file_url.startswith(_LINK_PREFIXES)]
            for resolution, results in response.data.items()
        }
        text = f"Versions of **{as_text(title.name)}**:"
        if any(r.title_match is not False for results in found.values() for r in results):
            found = {
                resolution: [r for r in results if r.title_match is not False]
                for resolution, results in found.items()
            }
        elif any(found.values()):
            text += _OTHER_TITLES_NOTE
        if title.resolution and any(found.values()):
            if found.get(title.resolution):
                found = {title.resolution: found[title.resolution]}
            else:
                text += _NO_SUCH_RESOLUTION_NOTE.format(resolution=title.resolution)
        options = [
            self._version(title, resolution, result, redo_job_id)
            for resolution, results in found.items()
            for result in self._best_seeded(results)
        ]
        if not options:
            await reply.say(
                _NO_VERSIONS_TEXT.format(name=as_text(title.name)),
                view=self._nothing_found_view(title) if redo_job_id is None else None,
            )
            return
        await reply.offer(f"{text}{note}", options, placeholder="Choose a version to add...")

    def _best_seeded(self, results: Sequence[TorrentResult]) -> list[TorrentResult]:
        ranked = sorted(results, key=lambda result: result.seeders, reverse=True)
        return ranked[: self._config.torrent_results_per_resolution]

    def _version(
        self, title: Title, resolution: str, result: TorrentResult, redo_job_id: str | None
    ) -> Option:
        release = Release(title, result.file_name, result.file_url, redo_job_id)
        details = torrent_details(result)
        ask = partial(self._confirm_release, release=release, details=details)
        return Option(
            label=f"{resolution} - {result.file_name}",
            details=details,
            # A redo deletes the original download, so even a pick asks.
            act=partial(self.submit, release=release) if redo_job_id is None else ask,
            by_text=ask,
        )

    async def _confirm_release(self, reply: Reply, *, release: Release, details: str) -> None:
        text = f"Add **{as_text(release.name)}**?\n{details}"
        label, style = ADD_LABEL, discord.ButtonStyle.primary
        if release.redo_job_id is not None:
            text += f"\n**It replaces the download of {as_text(release.title.name)}.**"
            label, style = REPLACE_LABEL, discord.ButtonStyle.danger
        submit = partial(self.submit, release=release)
        await reply.say(text, view=ActView(ActButton(label, submit, once=True, style=style)))

    async def submit(
        self, reply: Reply, *, release: Release, existing: ExistingCopy = ExistingCopy.ASK
    ) -> None:
        """Only a button or a pick from the menu leads here."""
        title = release.title
        if title.tmdb_id is None:
            await reply.say(DOWNLOAD_FAILED_MESSAGE)
            return
        if release.redo_job_id is not None:
            response = await self._client.redo(
                release.redo_job_id,
                release.source_url,
                title.media_type,
                title.tmdb_id,
                release.name,
                season=title.season,
                episode=title.episode,
            )
        else:
            response = await self._client.download(
                release.source_url,
                title.media_type,
                title.tmdb_id,
                release.name,
                season=title.season,
                episode=title.episode,
                existing=existing,
            )
        if isinstance(response, GatewayError) and response.code == COPY_IN_LIBRARY_CODE:
            await self._ask_about_copy(
                reply,
                response.detail,
                lambda reply, answer: self.submit(reply, release=release, existing=answer),
            )
        elif not isinstance(response, DownloadResponse):
            await reply.say(await self._why_not(response))
        else:
            await self._say_started(reply, title)

    async def _say_started(self, reply: Reply, title: Title) -> None:
        await reply.say(
            f"Adding **{as_text(title.name)}** to the library.",
            view=ActView(ActButton("Progress", self._actions.status.transfers)),
        )

    async def _why_not(self, refusal: GatewayError | None) -> str:
        """Why a download was refused, when the gateway can say. Some refusals
        carry their own detail. Otherwise an unbound VPN is the one cause worth
        naming, since every download is refused until it is bound again."""
        if refusal is not None and refusal.code in SHOWN_ERROR_CODES:
            return refusal.detail
        health = await self._client.health()
        if health is not None and not health.vpn_interface_bound:
            return VPN_NOT_BOUND_MESSAGE
        return DOWNLOAD_FAILED_MESSAGE
