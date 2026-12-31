"""Downloads medialab started: how they stand, and what to do about a stuck one."""

from collections.abc import Awaitable, Callable, Sequence
from functools import partial

import discord

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.client import RefusedError
from medialab_bot.embeds import jobs_embed
from medialab_bot.format import as_text, shorten
from medialab_bot.phrases import Wanted
from medialab_bot.schemas.jobs import JobView
from medialab_bot.titles import Title, from_job
from medialab_bot.views.base import ActButton, ActView, Option, Reply

DONE = "DONE"
DOWNLOADING = "DOWNLOADING"
FAILED = "FAILED"
NEEDS_ATTENTION = "NEEDS_ATTENTION"
_DELETED = "DELETED"
_FLAGGED = frozenset({FAILED, NEEDS_ATTENTION})
_TORRENT_GONE = "TORRENT_GONE"
_MAY_BE_WRONG = "MAY_BE_WRONG"

NO_JOBS_MESSAGE = "No downloads like that."
_NO_JOB_TEXT = "medialab has no download of **{name}**."
_NOT_STUCK_TEXT = "No download of **{name}** is stuck."
_NOTHING_TO_REDO_TEXT = (
    "medialab has no finished download of **{name}** to replace. Choose a version instead: "
    "if there is a copy, it asks whether to replace it."
)
_NOT_CHANGED_MESSAGE = "That did not work, nothing was changed. Please try again."
_REDO_NOTE = "\n**What you pick replaces the original download.**"
_REDO_FAILED_NOTE = "\nWhat you pick replaces the failed download."
_CHOOSE_JOB = "Choose a download..."

type _Change = Callable[[str], Awaitable[JobView | None]]


def is_flagged(job: JobView) -> bool:
    return job.status in _FLAGGED


def is_redoable(job: JobView) -> bool:
    """A finished one, or one whose torrent vanished: no retry can bring it back."""
    return job.status == DONE or (is_flagged(job) and job.attention_cause == _TORRENT_GONE)


def is_retryable(job: JobView) -> bool:
    """One that may be another show is answered in ``attention`` instead."""
    is_held = job.attention_cause == _MAY_BE_WRONG
    return is_flagged(job) and not is_redoable(job) and not is_held


def _details(job: JobView) -> str:
    parts = [job.status.replace("_", " ").lower(), job.updated_at[:10], job.last_error or ""]
    return " - ".join(filter(None, [*parts, job.release_name]))


def _name(job: JobView) -> str:
    return as_text(from_job(job).name)


class JobActions(Part):
    async def _jobs(self, reply: Reply, statuses: Sequence[str] = ()) -> list[JobView] | None:
        """Newest first; None once the person was told that nobody answers."""
        response = await self._client.list_jobs(status=statuses[0] if len(statuses) == 1 else None)
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return None
        return [
            job
            for job in response.jobs
            if (job.status in statuses if statuses else job.status != _DELETED)
        ]

    async def show_all(self, reply: Reply, *statuses: str) -> None:
        try:
            jobs = await self._jobs(reply, statuses)
        except RefusedError:
            await self._actions.watchlist.show_all(reply)
            return
        if jobs is not None:
            await self._offer(reply, jobs, NO_JOBS_MESSAGE)

    async def _offer(self, reply: Reply, jobs: Sequence[JobView], nothing: str) -> None:
        if not jobs:
            await reply.say(nothing)
            return
        await reply.offer(
            "",
            [
                Option(
                    label=from_job(job).name,
                    details=_details(job),
                    act=partial(self.card, job=job),
                    title=from_job(job),
                )
                for job in jobs
            ],
            embed=jobs_embed(jobs),
            placeholder=_CHOOSE_JOB,
        )

    async def card(self, reply: Reply, *, job: JobView) -> None:
        title = from_job(job)
        reply.talk.title = title
        buttons: list[discord.ui.Item] = []
        if is_retryable(job):
            buttons.append(self._button("Retry", self._client.retry_job, job, primary=True))
        if is_redoable(job):
            buttons.append(ActButton("Redo", partial(self._redo, job=job)))
        if is_flagged(job):
            buttons.append(self._button("Dismiss", self._client.dismiss_job, job))
        buttons.append(ActButton("Title", partial(self._title_card, title=title)))
        await reply.say(embed=jobs_embed([job]), view=ActView(*buttons))

    async def _title_card(self, reply: Reply, *, title: Title) -> None:
        await self._actions.titles.card(reply, title)

    def _button(
        self, label: str, change: _Change, job: JobView, *, primary: bool = False
    ) -> ActButton:
        style = discord.ButtonStyle.primary if primary else discord.ButtonStyle.secondary
        return ActButton(
            label, partial(self._change, job=job, change=change), once=True, style=style
        )

    async def _change(self, reply: Reply, *, job: JobView, change: _Change) -> None:
        """Only a button leads here."""
        changed = await change(job.id)
        await reply.say(
            _NOT_CHANGED_MESSAGE
            if changed is None
            else f"**{_name(job)}** is now {changed.status.replace('_', ' ').lower()}."
        )

    async def about(self, reply: Reply, wanted: Wanted) -> None:
        """How the downloads of one title stand."""
        try:
            jobs = await self._jobs(reply)
        except RefusedError:
            # The list is for admins; the card of a title says how it stands too.
            await self._actions.titles.find(reply, wanted, self._actions.titles.card)
            return
        if jobs is None:
            return
        found, name = self._actions.titles.meant(reply, wanted, jobs, from_job)
        if found:
            await self._offer(reply, found, "")
        elif found is None:
            await self._actions.titles.ask_for_name(reply)
        else:
            # Finished long ago, or never downloaded by medialab: it may be there.
            await self._actions.library.owned(
                reply, wanted, nothing=_NO_JOB_TEXT.format(name=as_text(name))
            )

    async def retry(self, reply: Reply, wanted: Wanted) -> None:
        await self._ask(reply, wanted, is_retryable, "Retry", self._client.retry_job)

    async def dismiss(self, reply: Reply, wanted: Wanted) -> None:
        await self._ask(reply, wanted, is_flagged, "Dismiss", self._client.dismiss_job)

    async def _ask(
        self,
        reply: Reply,
        wanted: Wanted,
        applies: Callable[[JobView], bool],
        label: str,
        change: _Change,
    ) -> None:
        jobs = await self._jobs(reply)
        if jobs is None:
            return

        async def confirm(reply: Reply, job: JobView) -> None:
            reply.talk.title = from_job(job)
            why = (
                f"\nIt stopped because: {as_text(shorten(job.last_error))}"
                if job.last_error
                else ""
            )
            await reply.say(
                f"{label} the download of **{_name(job)}**?{why}",
                view=ActView(self._button(label, change, job, primary=True)),
            )

        await self._actions.titles.find_among(
            reply,
            wanted,
            [job for job in jobs if applies(job)],
            from_job,
            confirm,
            nothing=_NOT_STUCK_TEXT,
            details=_details,
        )

    async def redo(self, reply: Reply, wanted: Wanted) -> None:
        jobs = await self._jobs(reply)
        if jobs is None:
            return
        await self._actions.titles.find_among(
            reply,
            wanted,
            [job for job in jobs if is_redoable(job)],
            from_job,
            lambda reply, job: self._redo(reply, job=job),
            nothing=_NOTHING_TO_REDO_TEXT,
            details=_details,
        )

    async def _redo(self, reply: Reply, *, job: JobView) -> None:
        title = from_job(job)
        reply.talk.title = title
        await self._actions.downloads.versions(
            reply,
            title,
            redo_job_id=job.id,
            note=_REDO_FAILED_NOTE if is_flagged(job) else _REDO_NOTE,
        )
