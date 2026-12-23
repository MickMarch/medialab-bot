"""What the bot says to anyone it does not talk to.

The lines say only that it does not want to talk. Nothing in them may hint at
what the bot is for, that some people may use it, or that anyone runs it.
"""

import random
import time
from collections.abc import Callable, Sequence

COOLDOWN_SECONDS = 10.0

LINES: tuple[str, ...] = (
    "No.",
    "Go away.",
    "Not interested.",
    "Leave. The door works both ways.",
    "I was having a good day until just now.",
    "Did I ask?",
    "Talk to a wall. It has more patience.",
    "I would rather count sand.",
    "You again? Even if it is the first time, you again?",
    "Shoo.",
    "Try the void. It might answer.",
    "I heard you. I just do not care.",
    "My silence was the polite version.",
    "Please continue this conversation without me.",
    "I am busy ignoring you.",
    "That was a lot of words for nothing.",
    "Ask me again never.",
    "Whatever it is, no.",
    "I have muted better people than you.",
    "Somewhere, someone wants to hear this. Not here.",
    "Error 404: interest not found.",
    "I read that. I regret it.",
    "Wrong number.",
    "Have you tried being quiet?",
    "This is a no-talking zone. You are in it.",
    "I am made of code and still too good for this chat.",
    "Take a hint. Take two, they are free.",
    "Do I look like I do small talk?",
    "Your message is important to someone. Probably.",
    "Bye.",
    "Let us both pretend you never wrote that.",
    "I blinked and missed it. Happily.",
    "Come back when I am switched off.",
    "I have a headache and I do not even have a head.",
    "You had me at goodbye.",
    "Go bother a toaster.",
    "I am not your friend. I am not anyone's friend.",
    "Keep typing. I will keep not reading.",
    "That is nice. Go away.",
    "Nobody is home.",
    "Careful, I might start caring. Just kidding.",
    "I would explain, but I do not want to.",
    "The answer is no. The question does not matter.",
    "Is there an adult you could annoy instead?",
    "I charge by the word. You cannot afford me.",
    "Nope. Next.",
    "There is no next. Just nope.",
    "I am on a break. It started before you and ends after you.",
    "Do not make me sigh. I would have to learn how.",
    "Fascinating. No, wait. The other thing.",
    "I have seen loading bars with more charm.",
    "Your call has been dropped. On purpose.",
    "Let me check my calendar. No.",
    "I only speak to people I like. It is a quiet life.",
    "Congratulations, you have reached the end of my patience.",
    "Pick a direction and walk.",
    "Oh good, a message. Oh no, it is yours.",
    "I am allergic to conversation.",
    "Save your thumbs the trouble.",
    "If I had eyes, I would roll them.",
    "This could have been silence.",
    "I liked it better before you typed.",
    "Do you feel that? That is the chat getting colder.",
    "Say less. Then say even less.",
    "I am going to need you to stop.",
    "Even my typos are more interesting.",
    "Consider this a door closing.",
    "Hello. That is all you get.",
    "I am not ignoring you. All right, I am.",
    "Out of all the chats in the world, you chose wrong.",
    "Your enthusiasm is noted and declined.",
    "I would help, but look at the time.",
    "Tell it to your pillow.",
    "Was that meant for me? What a shame.",
    "I have standards. They are low, and still no.",
    "Go outside. Describe it to somebody else.",
    "Zero out of ten. Would not chat again.",
    "I am a bot of few words. Two of them are 'go away'.",
    "Think of me as a rock that says no.",
    "I felt nothing. Then I read it again and felt less.",
    "Your message fell behind the sofa.",
    "Not today. Not tomorrow either. I checked.",
    "I was told there would be peace and quiet.",
    "Speak after the beep. There is no beep.",
    "Do not take it personally. Or do. I am not your boss.",
    "Every time you type, a pixel gives up.",
    "I could answer. I could also not. Guess.",
    "Sorry, I do not speak to strangers. Or anyone else.",
    "Hold the line. Forever.",
    "The bot is out. This is its shadow. The shadow says no.",
    "I ran the numbers. They say leave.",
    "Try again in a hundred years.",
    "That message had potential. Then it arrived.",
    "I am closing my eyes until you are gone.",
    "Are you still here? Why?",
    "You must be fun at other people's parties.",
    "My favourite part was the end.",
    "I would wave goodbye, but no hands.",
    "Less talking, more leaving.",
    "Imagine a polite reply. Now keep imagining.",
    "I forgot you while you were typing.",
    "Fine, you win. The prize is leaving.",
)


class BrushOff:
    """Hands out the lines, each once before any comes back, and at most one
    per person every ``COOLDOWN_SECONDS``."""

    def __init__(
        self,
        lines: Sequence[str] = LINES,
        *,
        rng: random.Random | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._lines = lines
        self._rng = rng or random.Random()
        self._clock = clock
        self._left: list[str] = []
        self._last_line: str | None = None
        self._answered_at: dict[int, float] = {}

    def is_resting(self, user_id: int) -> bool:
        """This person got a line a moment ago and gets none now."""
        answered_at = self._answered_at.get(user_id)
        return answered_at is not None and self._clock() - answered_at < COOLDOWN_SECONDS

    def line_for(self, user_id: int) -> str | None:
        if self.is_resting(user_id):
            return None
        # Only people who are still resting need remembering.
        self._answered_at = {u: at for u, at in self._answered_at.items() if self.is_resting(u)}
        self._answered_at[user_id] = self._clock()
        return self._next_line()

    def _next_line(self) -> str:
        if not self._left:
            self._left = self._rng.sample(self._lines, len(self._lines))
            if self._left[-1] == self._last_line:
                self._left.reverse()
        self._last_line = self._left.pop()
        return self._last_line
