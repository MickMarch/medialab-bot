"""From what a message asks for to the job that does it.

Nothing here starts, stops or deletes: those jobs show what was understood, with
a button. Only looking, and what is easy to undo (whether a title is added or only news about it
is sent, check, messages on and off), happens at once."""

from collections.abc import Awaitable, Callable

from medialab_bot.actions import Actions
from medialab_bot.actions.jobs import DONE, FAILED, NEEDS_ATTENTION
from medialab_bot.actions.part import TitleAct
from medialab_bot.phrases import Intent, Request, Wanted
from medialab_bot.small_talk import LINES, SmallTalk
from medialab_bot.tally import Kind
from medialab_bot.views.base import Reply
from medialab_bot.views.menu import MENU_TEXT, MenuView

HELP_TEXT = """**Just write it.** For example:
**Find** `dune`, `dune 2021`, `movies with zendaya`, `who is in dune`, `trailer for dune`
**Add** `add dune`, `add the bear`, `add the bear season 2`, `the bear s02e05`, `dune in 4k`
**Discover** `what's popular`, `popular horror movies`, `new shows`
**Coming up** `coming up`, `upcoming`, `keep adding the bear`, `stop adding the bear`, \
`keep me posted about dune`
**Episodes** `episodes of the bear`, `what am I missing from the bear`
**Jobs** `what's downloading`, `is dune done`, `what failed`, `retry dune`, `redo dune`
**Attention** `attention`: what needs you, one by one
**Library** `do I have dune`, `what movies do I have`, `delete dune`, `done with dune`
**Other** `how much space is left`, `stop seeding`, `messages on`, `clear chat`, `link`, `menu`

After a list, `the second one` works, and after a title, `add it` or `season 2`.
For a title that sounds like a command, use quotes: `"get out"`.
Nothing is added, stopped or deleted before you press its button.
React with \N{WASTEBASKET}\N{VARIATION SELECTOR-16} to a message of mine and I delete it."""
MISSED_TEXT = (
    "I did not get that, and found no such title. Try `add dune`, `what's downloading` "
    "or `upcoming`, or pick one:"
)

type _Run = Callable[[Reply, Request], Awaitable[None]]


class Commands:
    def __init__(self, actions: Actions, talk: SmallTalk | None = None) -> None:
        self._actions = actions
        self._talk = talk or SmallTalk()
        a = actions

        def on_title(act: TitleAct) -> _Run:
            async def run(reply: Reply, request: Request) -> None:
                await a.titles.find(reply, _wanted(request), act)

            return run

        def in_a_list(act: Callable[[Reply, Wanted], Awaitable[None]]) -> _Run:
            return lambda reply, request: act(reply, _wanted(request))

        def plain(act: Callable[[Reply], Awaitable[None]]) -> _Run:
            return lambda reply, _: act(reply)

        self._runs: dict[Intent, _Run] = {
            Intent.PERSON: lambda reply, r: a.people.find(reply, r.person or r.text, r.media_type),
            Intent.CAST: on_title(a.titles.cast),
            Intent.TRAILER: on_title(a.titles.trailer),
            Intent.ADD: on_title(a.downloads.add),
            Intent.DOWNLOAD: on_title(a.downloads.confirm),
            Intent.CHOOSE: on_title(a.downloads.choose),
            Intent.POPULAR: lambda reply, r: a.discover.popular(reply, r.media_type, r.genre),
            Intent.WATCHLIST: lambda reply, r: a.watchlist.show_all(reply, r.media_type),
            Intent.UPCOMING: lambda reply, r: a.watchlist.upcoming(reply, r.media_type),
            Intent.FOLLOW: on_title(a.watchlist.options),
            Intent.KEEP_POSTED: on_title(a.watchlist.keep_posted),
            Intent.PAUSE: in_a_list(a.watchlist.pause),
            Intent.RESUME: in_a_list(a.watchlist.resume),
            Intent.CHECK: in_a_list(a.watchlist.check),
            Intent.UNFOLLOW: in_a_list(a.watchlist.stop),
            Intent.EPISODES: on_title(a.episodes.overview),
            Intent.MISSING: on_title(a.episodes.missing),
            Intent.TRANSFERS: plain(a.status.transfers),
            Intent.JOB: in_a_list(a.jobs.about),
            Intent.JOBS: plain(a.jobs.show_all),
            Intent.FAILED: lambda reply, _: a.jobs.show_all(reply, FAILED, NEEDS_ATTENTION),
            Intent.ATTENTION: plain(a.attention.start),
            Intent.DONE_WITH: in_a_list(a.library.done_with),
            Intent.FINISHED: lambda reply, _: a.jobs.show_all(reply, DONE),
            Intent.RETRY: in_a_list(a.jobs.retry),
            Intent.DISMISS: in_a_list(a.jobs.dismiss),
            Intent.REDO: in_a_list(a.jobs.redo),
            Intent.OWNED: in_a_list(a.library.owned),
            Intent.LIBRARY: lambda reply, r: a.library.show_all(reply, r.media_type),
            Intent.DELETE: self._delete,
            Intent.STORAGE: plain(a.status.storage),
            Intent.STOP_SEEDING: plain(a.status.ask_stop_seeding),
            Intent.MESSAGES: plain(a.status.ask_messages),
            Intent.MESSAGES_ON: lambda reply, _: a.status.messages(reply, on=True),
            Intent.MESSAGES_OFF: lambda reply, _: a.status.messages(reply, on=False),
            Intent.CLEAR_CHAT: plain(a.chat.ask_clear),
            Intent.WEBSITE: plain(a.status.website),
            Intent.CHANGE_WEBSITE: lambda reply, r: a.status.ask_new_address(reply, r.address),
            Intent.MENU: lambda reply, _: reply.say(MENU_TEXT, view=MenuView(a)),
            Intent.HELP: lambda reply, _: reply.say(HELP_TEXT, view=MenuView(a)),
        }

    async def _delete(self, reply: Reply, request: Request) -> None:
        if request.wanted is None:
            await self._actions.library.show_all(reply)
        else:
            await self._actions.library.delete(reply, request.wanted)

    async def run(self, reply: Reply, request: Request) -> Kind:
        """Answer, and say what kind of message it was."""
        if request.intent in LINES:
            if request.intent is Intent.CANCEL:
                reply.talk.forget()
            await reply.say(self._talk.line(request.intent))
            return Kind.TALK
        if request.intent is Intent.FIND:
            if await self._actions.titles.find(reply, _wanted(request)):
                return Kind.TITLE
            await reply.say(MISSED_TEXT, view=MenuView(self._actions))
            return Kind.MISSED
        await self._runs[request.intent](reply, request)
        return Kind.COMMAND


def _wanted(request: Request) -> Wanted:
    return request.wanted or Wanted(text=request.text, name=request.text)
