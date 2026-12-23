"""Finding the title someone means, at TMDB or in a list medialab already has."""

import re
import unicodedata
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher

from medialab_bot.client import OrchestratorClient
from medialab_bot.phrases import Wanted
from medialab_bot.titles import Title, from_search

_NOT_A_WORD = re.compile(r"[\W_]+")
_ARTICLES = ("the ", "a ", "an ")
# In a list medialab has, a near miss is worth showing. Whoever acts on one
# without a button has to ask ``is_named`` first.
_SIMILAR_ENOUGH = 0.8


def plain(text: str) -> str:
    """Lower case without accents and punctuation, for comparing titles."""
    decomposed = unicodedata.normalize("NFKD", text.replace("'", "").replace("’", ""))
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(_NOT_A_WORD.sub(" ", letters.casefold()).split())


def _without_article(text: str) -> str:
    """ "Truman Show" is how people write "The Truman Show"."""
    article = next((a for a in _ARTICLES if text.startswith(a)), "")
    return text[len(article) :]


def _named[T](items: Sequence[tuple[T, Title]], name: str) -> list[T]:
    """Those with this name; without any, those that differ in the article."""
    looked_for = plain(name)
    names = [(item, plain(title.title)) for item, title in items]
    return [item for item, text in names if text == looked_for] or [
        item for item, text in names if _without_article(text) == _without_article(looked_for)
    ]


def _pairs(titles: Sequence[Title]) -> list[tuple[Title, Title]]:
    return [(title, title) for title in titles]


async def _search(client: OrchestratorClient, name: str) -> list[Title] | None:
    response = await client.search_tmdb(name)
    if response is None:
        return None
    found = (from_search(result, typed=name) for result in response.data)
    return [title for title in found if title is not None]


async def titled_exactly(client: OrchestratorClient, text: str) -> list[Title]:
    """Titles that are this text and nothing else."""
    return [t for t in await _search(client, text) or [] if plain(t.title) == plain(text)]


def _of_the_kind(title: Title, wanted: Wanted) -> bool:
    return wanted.media_type in (None, title.media_type) and (
        wanted.year is None or title.year in (None, str(wanted.year))
    )


async def find_titles(client: OrchestratorClient, wanted: Wanted) -> list[Title] | None:
    """What TMDB has, best first; None when nobody answers. A title found by all
    that was written wins over reading part of it as a season or a year."""
    as_written: list[Title] = []
    for reading in wanted.readings:
        if reading == wanted.name:
            continue
        as_written = await _search(client, reading) or []
        exact = _named(_pairs(as_written), reading)
        if exact:
            return exact
    found = await _search(client, wanted.name)
    if found is None:
        return None
    return [t for t in found if _of_the_kind(t, wanted)] or as_written or found


def is_named(title: Title, wanted: Wanted) -> bool:
    """Whether this is the title that was written, not one that resembles it."""
    if any(_named([(title, title)], reading) for reading in wanted.readings):
        return True
    return bool(_named([(title, title)], wanted.name)) and _of_the_kind(title, wanted)


def the_one(titles: Sequence[Title], wanted: Wanted) -> Title | None:
    """The only title, or the only one with exactly this name. A year that was
    written has to fit, unless it is part of the name."""
    fitting = [t for t in titles if _of_the_kind(t, wanted) or is_named(t, wanted)]
    if len(titles) == 1:
        return fitting[0] if fitting else None
    exact = [t for t in fitting if is_named(t, wanted)]
    if len(exact) > 1:
        exact = [t for t in exact if plain(t.title) in map(plain, (*wanted.readings, wanted.name))]
    return exact[0] if len(exact) == 1 else None


def among[T](items: Sequence[T], wanted: Wanted, as_title: Callable[[T], Title]) -> list[T]:
    """Those of a list that ``wanted`` can mean: the same name, else those that
    hold all its words, else similar ones."""
    everything = [(item, as_title(item)) for item in items]
    fitting = [(item, title) for item, title in everything if _of_the_kind(title, wanted)]
    for reading in wanted.readings:
        # A shorter reading that is the name leaves a year or a type to respect.
        same = _named(fitting if reading == wanted.name else everything, reading)
        if same:
            return same
    same = _named(fitting, wanted.name)
    if same:
        return same
    for pool, text in [(fitting, wanted.name), *((everything, r) for r in wanted.readings[-1:])]:
        words = set(plain(text).split())
        holding = [i for i, title in pool if words and words <= set(plain(title.title).split())]
        if holding:
            return holding
    # Comparing is slow, and remembers what it knows about the second text.
    matcher = SequenceMatcher(None, "", plain(wanted.name))
    similar = []
    for item, title in fitting:
        matcher.set_seq1(plain(title.title))
        if (
            matcher.real_quick_ratio() >= _SIMILAR_ENOUGH
            and matcher.quick_ratio() >= _SIMILAR_ENOUGH
            and matcher.ratio() >= _SIMILAR_ENOUGH
        ):
            similar.append(item)
    return similar
