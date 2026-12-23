"""Finding the title someone means, at TMDB or in a list medialab already has."""

import re
import unicodedata
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher

from medialab_bot.client import OrchestratorClient
from medialab_bot.phrases import Wanted
from medialab_bot.titles import Title, from_search

_NOT_A_WORD = re.compile(r"[\W_]+")
# In a list medialab has, a near miss is worth showing; nothing happens without a button.
_SIMILAR_ENOUGH = 0.8


def plain(text: str) -> str:
    """Lower case without accents and punctuation, for comparing titles."""
    decomposed = unicodedata.normalize("NFKD", text.replace("'", "").replace("’", ""))
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(_NOT_A_WORD.sub(" ", letters.casefold()).split())


def _same(titles: Sequence[Title], name: str) -> list[Title]:
    return [title for title in titles if plain(title.title) == plain(name)]


async def _search(client: OrchestratorClient, name: str) -> list[Title] | None:
    response = await client.search_tmdb(name)
    if response is None:
        return None
    found = (from_search(result, typed=name) for result in response.data)
    return [title for title in found if title is not None]


async def titled_exactly(client: OrchestratorClient, text: str) -> list[Title]:
    """Titles that are this text and nothing else."""
    return _same(await _search(client, text) or [], text)


async def find_titles(client: OrchestratorClient, wanted: Wanted) -> list[Title] | None:
    """What TMDB has, best first; None when nobody answers. A title found by all
    that was written wins over reading part of it as a season or a year."""
    if wanted.text != wanted.name:
        exact = await titled_exactly(client, wanted.text)
        if exact:
            return exact
    found = await _search(client, wanted.name)
    if found is None:
        return None
    if wanted.media_type is not None:
        found = [t for t in found if t.media_type is wanted.media_type]
    if wanted.year is not None:
        that_year = [t for t in found if t.year == str(wanted.year)]
        found = that_year or await _search(client, wanted.text) or found
    return found


def the_one(titles: Sequence[Title], wanted: Wanted) -> Title | None:
    """The only title, or the only one with exactly this name."""
    if len(titles) == 1:
        return titles[0]
    exact = _same(titles, wanted.name)
    return exact[0] if len(exact) == 1 else None


def among[T](items: Sequence[T], wanted: Wanted, as_title: Callable[[T], Title]) -> list[T]:
    """Those of a list that ``wanted`` can mean: the same name, else those that
    hold all its words, else similar ones."""
    titles = [(item, as_title(item)) for item in items]
    if wanted.media_type is not None:
        titles = [(i, t) for i, t in titles if t.media_type is wanted.media_type]
    if wanted.year is not None:
        titles = [(i, t) for i, t in titles if t.year in (None, str(wanted.year))]
    for text in (wanted.text, wanted.name):
        same = [item for item, title in titles if plain(title.title) == plain(text)]
        if same:
            return same
    words = set(plain(wanted.name).split())
    holding = [item for item, title in titles if words and words <= set(plain(title.title).split())]
    return holding or [
        item
        for item, title in titles
        if SequenceMatcher(None, plain(title.title), plain(wanted.name)).ratio() >= _SIMILAR_ENOUGH
    ]
