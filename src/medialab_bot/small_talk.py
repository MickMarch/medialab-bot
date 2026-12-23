"""Answers to what is not a job. Kept apart so that styles can be added later."""

import random
from collections.abc import Mapping, Sequence

from medialab_bot.phrases import Intent

LINES: Mapping[Intent, Sequence[str]] = {
    Intent.THANKS: ("You're welcome.", "Any time.", "Happy to help.", "No problem."),
    Intent.SORRY: ("All good.", "Already forgotten.", "No harm done."),
    Intent.HOW_ARE_YOU: (
        "Fine, thanks. What do you want to watch?",
        "Good. Every light is green in here.",
        "Can't complain. What are we watching?",
    ),
    Intent.WHO_ARE_YOU: (
        "I'm medialab's bot. I find, download and look after movies and shows. No AI in here, "
        "only a long list of phrases: write `help` to see them.",
    ),
    Intent.JOKE: (
        "Why did the torrent break up? No seeders, no commitment.",
        "I'd tell you a joke about buffering, but it's still load...",
        "My favourite exercise is running a series into the ground.",
        "What do you call a movie nobody seeds? A silent film.",
        "I watched a documentary about a magnet. Very attractive link.",
        "They said the sequel was better. They were downloading the wrong file.",
    ),
    Intent.GOODBYE: ("Good night.", "See you.", "Bye. I'll keep the downloads company."),
    Intent.YES: (
        "Writing that starts nothing. Press the button under my last message if you mean it.",
    ),
    Intent.CANCEL: ("Fine, forgotten. A button you don't press does nothing.",),
}


class SmallTalk:
    """Never the same line twice in a row, as long as there is another."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._last: dict[Intent, str] = {}

    def line(self, intent: Intent) -> str:
        lines = [line for line in LINES[intent] if line != self._last.get(intent)] or LINES[intent]
        self._last[intent] = self._rng.choice(lines)
        return self._last[intent]
