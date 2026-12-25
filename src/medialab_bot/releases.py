"""Which buttons a movie gets, by whether it is in cinemas or out at home, and
how release dates read. The table is in docs/specs/following.md of the workspace."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import batched
from urllib.parse import quote_plus

from medialab_contracts import (
    EndedTitle,
    FollowedTitle,
    MovieReleaseState,
    ReleaseKind,
    UpcomingRelease,
)

from medialab_bot.format import as_text

SHOWTIMES_LABEL = "Showtimes"
_SHOWTIMES_URL = "https://www.google.com/search?q={query}"
_SHOWTIMES_QUERY = "{title} showtimes near me"
_MAX_URL_LENGTH = 512  # of a Discord button
_UNDATED_PER_LINE = 5
_SOON_DAYS = 7
_SOON_HEADING = f"**Next {_SOON_DAYS} days**"
_LATER_HEADING = "**Later**"
_UNDATED_HEADING = "**No date yet**"
_ENDED_HEADING = "**Cancelled or ended**"
_KIND_TEXT = {
    ReleaseKind.CINEMA: "in cinemas",
    ReleaseKind.HOME: "out at home",
    ReleaseKind.EPISODE: "",
    ReleaseKind.SEASON_START: "starts",
}


@dataclass(frozen=True)
class MovieButtons:
    """What a movie outside the library offers."""

    one_tap: bool = True
    choose: bool = True
    follow: bool = True
    showtimes: bool = False
    dates: str = ""


ALL_BUTTONS = MovieButtons()
"""For dates that could not be read."""


def local_today() -> date:
    """The day at home (``TZ``)."""
    return datetime.now().astimezone().date()


def day_text(day: date) -> str:
    """``28 December``, with the year when it is another one."""
    text = f"{day.day} {day:%B}"
    return text if day.year == local_today().year else f"{text} {day.year}"


def _dates_ahead(release: MovieReleaseState) -> str:
    today = local_today()
    days = ((ReleaseKind.CINEMA, release.cinema_date), (ReleaseKind.HOME, release.home_date))
    return " ".join(
        f"{_KIND_TEXT[kind].capitalize()} {day_text(day)}."
        for kind, day in days
        if day and day > today
    )


def movie_buttons(release: MovieReleaseState | None, year: str | None) -> MovieButtons:
    if release is None:
        return ALL_BUTTONS
    if release.out_at_home:
        return MovieButtons(follow=False)
    if release.in_cinemas:
        return MovieButtons(one_tap=False, showtimes=True, dates=_dates_ahead(release))
    is_undated = release.cinema_date is None and release.home_date is None
    if is_undated and year and year < str(local_today().year):
        # An old film that TMDB has no dates for is not one to wait for.
        return ALL_BUTTONS
    return MovieButtons(one_tap=False, choose=False, dates=_dates_ahead(release))


def showtimes_url(title: str) -> str:
    url = _SHOWTIMES_URL.format(query=quote_plus(_SHOWTIMES_QUERY.format(title=title)))
    # Letters outside English take up to twelve characters each.
    return url if len(url) <= _MAX_URL_LENGTH else showtimes_url(title[:-1])


def _release_line(release: UpcomingRelease) -> str:
    """``**Severance**, season 3 - starts 14 May``."""
    scope = "" if release.season is None else f", season {release.season}"
    if release.episode is not None:
        scope += f" episode {release.episode}"
    when = f"{_KIND_TEXT[release.kind]} {day_text(release.day)}".strip()
    return f"**{as_text(release.title)}**{scope} - {when}"


def upcoming_lines(
    releases: Sequence[UpcomingRelease],
    undated: Sequence[FollowedTitle],
    ended: Sequence[EndedTitle],
) -> list[str]:
    """The dates of the next days, the later ones, what was cancelled or has
    ended, and what has no date; only what there is. The longest group is last,
    where a full message is cut."""
    last_soon = local_today() + timedelta(days=_SOON_DAYS)
    lines: list[str] = []
    for heading, group in (
        (_SOON_HEADING, [r for r in releases if r.day <= last_soon]),
        (_LATER_HEADING, [r for r in releases if r.day > last_soon]),
    ):
        if group:
            lines += [heading, *map(_release_line, group), ""]
    if ended:
        lines.append(_ENDED_HEADING)
        lines += [f"**{as_text(t.title)}** - {t.ending.value}" for t in ended]
        lines.append("")
    if undated:
        lines.append(_UNDATED_HEADING)
        lines += [
            ", ".join(as_text(t.title) for t in row) for row in batched(undated, _UNDATED_PER_LINE)
        ]
    return lines
