"""What each person was just shown, so "the second one" and "it" mean something.

Kept only in memory: a restart costs nothing but writing the title again.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from medialab_bot.titles import Title
    from medialab_bot.views.base import Option

REMEMBERED_SECONDS = 30 * 60.0


@dataclass
class Talk:
    """``options`` is the last list, ``title`` the last title."""

    options: Sequence["Option"] = ()
    title: "Title | None" = None

    def now_about(self, options: Sequence["Option"]) -> None:
        """A list of other titles ends the talk about the last one."""
        self.options = tuple(options)
        titles = [option.title for option in options if option.title is not None]
        last = self.title
        if last is not None and titles and not any(t.is_same_as(last) for t in titles):
            self.title = None

    def forget(self) -> None:
        self.options, self.title = (), None


class Memory:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._talks: dict[int, tuple[float, Talk]] = {}

    def of(self, user_id: int) -> Talk:
        """This person's talk, a new one when the last is too long ago."""
        now = self._clock()
        self._talks = {
            user: (at, talk)
            for user, (at, talk) in self._talks.items()
            if now - at < REMEMBERED_SECONDS
        }
        _, talk = self._talks.get(user_id, (now, Talk()))
        self._talks[user_id] = now, talk
        return talk
