"""How many messages of each kind came in a day, never what they said. It shows
whether the phrases are any good."""

import logging
from collections import Counter
from collections.abc import Callable
from datetime import date
from enum import Enum

logger = logging.getLogger(__name__)


class Kind(str, Enum):
    COMMAND = "commands"
    TITLE = "titles"
    TALK = "small talk"
    MISSED = "not understood"


class Tally:
    def __init__(self, today: Callable[[], date] = date.today) -> None:
        self._today = today
        self._day = today()
        self._counts: Counter[Kind] = Counter()

    def note(self, kind: Kind) -> None:
        if self._today() != self._day:
            self.log()
        self._counts[kind] += 1

    def log(self) -> None:
        """At the end of a day, and when the bot stops."""
        if self._counts:
            counts = ", ".join(f"{self._counts[kind]} {kind.value}" for kind in Kind)
            logger.info("Messages on %s: %s", self._day.isoformat(), counts)
        self._day, self._counts = self._today(), Counter()
