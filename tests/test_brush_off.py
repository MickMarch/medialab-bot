import random
import re

import pytest

from medialab_bot.brush_off import COOLDOWN_SECONDS, LINES, BrushOff

ENOUGH_LINES = 100
LONGEST_LINE = 200
# Anything that hints at what the bot is for, or that some people may use it.
GIVEAWAYS = (
    r"media|movie|film|\bshows?\b|series|episode|watch|stream|download|torrent|server|jellyfin"
    r"|plex|search|librar|title|access|approv|permi|allow|authori|invit|\blists?\b|owner|admin"
    r"|command|menu|button|people i\b|stranger|friends? only|i was told"
    # Or remarks on who someone is.
    r"|adult|\bkids?\b|child"
)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _asked_by_many(brush_off: BrushOff, count: int) -> list[str | None]:
    return [brush_off.line_for(user_id) for user_id in range(count)]


def test_there_are_about_a_hundred_different_lines() -> None:
    assert len(LINES) >= ENOUGH_LINES
    assert len(set(LINES)) == len(LINES)
    assert all(0 < len(line) <= LONGEST_LINE for line in LINES)


@pytest.mark.parametrize("line", LINES)
def test_no_line_gives_anything_away(line: str) -> None:
    assert not re.search(GIVEAWAYS, line, re.IGNORECASE)


def test_every_line_is_used_before_one_comes_back() -> None:
    brush_off = BrushOff(rng=random.Random(1), clock=Clock())
    assert set(_asked_by_many(brush_off, len(LINES))) == set(LINES)


@pytest.mark.parametrize("seed", range(20))
def test_the_same_line_never_comes_twice_in_a_row(seed: int) -> None:
    brush_off = BrushOff(("a", "b"), rng=random.Random(seed), clock=Clock())
    said = _asked_by_many(brush_off, 20)
    assert all(one != other for one, other in zip(said, said[1:], strict=False))


def test_one_line_per_person_until_the_rest_is_over() -> None:
    clock = Clock()
    brush_off = BrushOff(clock=clock)
    assert brush_off.line_for(1)
    assert brush_off.line_for(1) is None
    assert brush_off.line_for(2)
    clock.now = COOLDOWN_SECONDS
    assert brush_off.line_for(1)
