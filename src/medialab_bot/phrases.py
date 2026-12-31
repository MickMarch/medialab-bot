"""What a message asks for. Pure text work: nothing here talks to anyone.

``PHRASES`` is the whole vocabulary. In a phrase, ``a|b`` is either word, a ``?``
at the end makes a word optional, and ``{title}``, ``{person}``, ``{type}`` and
``{genre}`` stand for what the person fills in. A phrase counts only when it fits
the whole message. Spec: docs/specs/chatbot.md in the workspace.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import lru_cache

from medialab_contracts import FollowStart, FollowStartMode, MediaType


class Intent(Enum):
    FIND = auto()
    PERSON = auto()
    CAST = auto()
    TRAILER = auto()
    DOWNLOAD = auto()
    CHOOSE = auto()
    POPULAR = auto()
    WATCHLIST = auto()
    UPCOMING = auto()
    ADD = auto()
    FOLLOW = auto()
    KEEP_POSTED = auto()
    PAUSE = auto()
    RESUME = auto()
    CHECK = auto()
    UNFOLLOW = auto()
    EPISODES = auto()
    MISSING = auto()
    TRANSFERS = auto()
    JOB = auto()
    JOBS = auto()
    FAILED = auto()
    ATTENTION = auto()
    DONE_WITH = auto()
    FINISHED = auto()
    RETRY = auto()
    DISMISS = auto()
    REDO = auto()
    OWNED = auto()
    LIBRARY = auto()
    DELETE = auto()
    STORAGE = auto()
    STOP_SEEDING = auto()
    MESSAGES = auto()
    MESSAGES_ON = auto()
    MESSAGES_OFF = auto()
    CLEAR_CHAT = auto()
    WEBSITE = auto()
    CHANGE_WEBSITE = auto()
    MENU = auto()
    HELP = auto()
    CANCEL = auto()
    YES = auto()
    THANKS = auto()
    SORRY = auto()
    HOW_ARE_YOU = auto()
    WHO_ARE_YOU = auto()
    JOKE = auto()
    GOODBYE = auto()


@dataclass(frozen=True)
class Wanted:
    """The title someone means."""

    text: str
    """As written. Checked first: "Open Season 2" is a movie, not a season."""
    name: str
    """Without what was understood as a year, a season or a resolution."""
    year: int | None = None
    season: int | None = None
    episode: int | None = None
    resolution: str | None = None
    media_type: MediaType | None = None
    start: FollowStart | None = None
    position: int | None = None
    """One of the last list, counted from 1; -1 is the last."""
    is_number: bool = False
    """"2" rather than "the second one": in a list of seasons, season 2."""
    refers_back: bool = False
    """"It": the title talked about last."""
    readings: tuple[str, ...] = ()
    """What the title itself could be, most words first: "Blade Runner 2049" is
    no movie of the year 2049, and "The Truman Show" is no show."""

    @property
    def called(self) -> str:
        """What to call it in an answer."""
        parts = [self.readings[-1] if self.readings else self.name]
        if self.season is not None:
            parts.append(f"season {self.season}")
        if self.episode is not None:
            parts.append(f"episode {self.episode}")
        return ", ".join(parts)


@dataclass(frozen=True)
class Request:
    intent: Intent
    text: str
    """The whole message, for searching it as a title after all."""
    wanted: Wanted | None = None
    person: str | None = None
    media_type: MediaType | None = None
    genre: str | None = None
    address: str | None = None
    """The new one, in "change the link to 192.168.1.20"."""
    maybe_title: bool = False
    """A title that is exactly this message would win: the words are everyday
    ones ("Get Out"), or a typing mistake was forgiven to read a command."""


_ANIMATION, _SCIENCE_FICTION = "animation", "sci"
# What people write, and the word that finds it in TMDB's own genre names, which
# differ between movies ("Science Fiction") and shows ("Sci-Fi & Fantasy").
GENRES = {
    "action": "action",
    "adventure": "adventure",
    "animated": _ANIMATION,
    "animation": _ANIMATION,
    "comedy": "comedy",
    "comedies": "comedy",
    "crime": "crime",
    "documentary": "documentary",
    "documentaries": "documentary",
    "drama": "drama",
    "family": "family",
    "fantasy": "fantasy",
    "history": "history",
    "horror": "horror",
    "kids": "kids",
    "music": "music",
    "mystery": "mystery",
    "romance": "romance",
    "romantic": "romance",
    "scifi": _SCIENCE_FICTION,
    "thriller": "thriller",
    "thrillers": "thriller",
    "war": "war",
    "western": "western",
    "westerns": "western",
}

_TYPES = {
    **dict.fromkeys(("movie", "movies", "film", "films"), MediaType.MOVIE),
    **dict.fromkeys(("show", "shows", "series"), MediaType.SHOW),
}

_LIST = "watchlist|list|following"
_AUTO = "auto download|downloads list?"
_MY = "my|the|our?"

PHRASES: tuple[tuple[Intent, tuple[str, ...]], ...] = (
    (
        Intent.MENU,
        ("menu", "hi", "hello", "hey", "yo", "start", "options", "show|open me? the? menu"),
    ),
    (
        Intent.HELP,
        (
            "help me?",
            "?",
            "commands",
            "what can you do",
            "what can i do|ask|say|write",
            "how does this|it work",
            "how do you work",
        ),
    ),
    (
        Intent.WEBSITE,
        (
            "the? link|url|website|webpage|address",
            "web ui|page|site|app|interface",
            "the web ui|page|site|app|interface",
            "what is the link|url|website|address",
            "what is the link|url|address to|for|of the? website|webpage|site|page",
            "what is the link|url|address to|for|of the? web ui|page|site|app",
            "give|send|show me? the? link|url|website|address",
            "give|send|show me? the? link|url|address to|for the? website|webpage|site|page",
            "give|send|show me? the? link|url|address to|for the? web ui|page|site|app",
            "where is the? website|webpage|link",
            "where is the? web ui|page|site|app",
            "how do i open|access|reach the? website|webpage",
            "how do i open|access|reach the? web ui|page|site|app",
        ),
    ),
    (
        Intent.CHANGE_WEBSITE,
        (
            "change|set|update|edit the? link|url|address",
            "change|set|update|edit the? web address",
            "change|set|update|edit the? website|webpage|web link|url|address",
            "change|set|update|edit the? link|url|address to|for|of the? website|webpage|site|page",
            "change|set|update|edit the? link|url|address to|for|of the? web ui|page|site|app",
        ),
    ),
    (Intent.CANCEL, ("cancel", "never mind", "nevermind", "nvm", "forget it", "cancel that|it")),
    (
        Intent.YES,
        ("yes", "yeah", "yep", "yup", "y", "sure", "do it", "go ahead", "confirm", "ok", "okay"),
    ),
    (
        Intent.THANKS,
        (
            "thanks",
            "thanks a lot",
            "thank you",
            "thank you so|very much",
            "thx",
            "ty",
            "cheers",
            "good job|bot|work",
            "nice work|job|one",
            "well done",
            "i love you",
            "you are the best",
            "you are great|awesome|amazing|good|nice",
        ),
    ),
    (Intent.SORRY, ("sorry", "i am sorry", "im sorry", "my bad", "i apologize|apologise")),
    (
        Intent.HOW_ARE_YOU,
        (
            "how are you",
            "how are you doing|feeling",
            "how are you today|now",
            "how is it going",
            "what is up",
            "sup",
            "are you ok|okay|mad|angry|happy|sad",
            "mood",
            "what is your mood",
        ),
    ),
    (
        Intent.WHO_ARE_YOU,
        ("who are you", "what are you", "what is your name", "are you a? bot|robot|human|ai"),
    ),
    (
        Intent.JOKE,
        ("joke", "tell me a? joke", "tell me another joke", "another joke", "make me laugh"),
    ),
    (
        Intent.GOODBYE,
        ("bye", "goodbye", "good bye", "good night", "goodnight", "see you|ya later?", "gn"),
    ),
    (
        Intent.STORAGE,
        (
            "storage",
            "space",
            "disk|storage|free space",
            "how much space|room|storage",
            "how much free? space|room|storage is left|free|there",
            "how much free? space|room|storage is there left",
            "how much free? space|room|storage do i|we have",
            "how much free? space|room|storage do i|we have left",
            "how much free? space|room|storage left",
            "how full is the? disk|drive|server",
            "is the? disk|drive full",
        ),
    ),
    (Intent.STOP_SEEDING, ("stop all? seeding|uploading",)),
    (
        Intent.MESSAGES_ON,
        (
            "messages|notifications on",
            "turn|switch on messages|notifications",
            "turn|switch the? messages|notifications on",
            "message|notify me",
            "message|notify|tell me when something|things is|are ready|new",
        ),
    ),
    (
        Intent.MESSAGES_OFF,
        (
            "messages|notifications off",
            "turn|switch off messages|notifications",
            "turn|switch the? messages|notifications off",
            "stop messages|notifications",
            "stop messaging|notifying me",
        ),
    ),
    (Intent.MESSAGES, ("messages", "notifications")),
    (
        # Not "delete the conversation" or "clear history": those are movies.
        Intent.CLEAR_CHAT,
        (
            "clear",
            "clear everything|all",
            "clear all? of? my|the|your|our|this? private? messages|chat|dms|conversation",
            "delete|remove|erase private? messages|dms",
            # "Delete the message" is a movie.
            "delete|remove|erase my|your|our private? messages|dms",
            "delete|remove|erase all of? my|the|your|our? private? messages|dms",
        ),
    ),
    (
        Intent.TRANSFERS,
        (
            "downloads",
            "downloading",
            "transfers",
            "progress",
            "status",
            "download progress|status",
            "show me? my|the? downloads",
            "what is downloading now?",
            "what is currently downloading",
            "what are you downloading",
            "how are the|my downloads",
            "how are the|my downloads doing|going",
            "how is the download",
            "how is the download doing|going",
            "is anything|something downloading",
        ),
    ),
    (
        Intent.ATTENTION,
        (
            "attention",
            "show me? what needs attention|me",
            "needs|need my? attention",
            "what needs my? attention",
            "what needs me",
            "what is waiting for me",
            "does|is anything need|needs|waiting for? me",
            "does anything need my? attention",
        ),
    ),
    (
        Intent.FAILED,
        (
            "what failed",
            "failed",
            "failed jobs|downloads",
            "show me? failed jobs|downloads",
            "did anything|something fail",
            "has anything|something failed",
            "any|the problems|errors|issues",
            "what is wrong|stuck|broken",
            "is anything|something wrong|stuck|broken",
        ),
    ),
    (
        Intent.FINISHED,
        (
            "what finished",
            "what is done|finished",
            "finished|done jobs|downloads",
            "what did you download",
        ),
    ),
    (Intent.JOBS, ("jobs", "show me? the? jobs", "latest|recent|last jobs|downloads")),
    (
        Intent.POPULAR,
        (
            "popular",
            "trending",
            "discover",
            "what is popular|trending|hot|new right? now?",
            "what {type} are popular|trending|hot|new right? now?",
            "what is popular|trending|new in {type}",
            "popular|trending|new|top|best|good {type}",
            "popular|trending|new|top|best|good {genre} {type}",
            "popular|trending|best {genre}",
            "{genre} {type}",
            "show me? popular|trending|new|top|best|good|some {type}",
            "show me? popular|trending|new|top|best|good|some {genre} {type}",
            "what should i|we watch",
            "something|anything good? to watch",
            "recommend me? something",
            "recommend me? a|some? {type}",
            "recommend me? a|some? {genre} {type}",
        ),
    ),
    (
        Intent.UPCOMING,
        (
            f"show? me? {_MY} upcoming {{type}}",
            f"show? me? {_MY} upcoming",
            f"show? me? {_MY} upcoming|coming releases|dates",
            f"show? me? {_MY} release dates",
            "what is coming|upcoming",
            "what is coming up|out|soon",
            "what is coming out soon",
            "what {type} are coming up|out|soon",
            "what {type} are coming out soon",
        ),
    ),
    (
        Intent.UNFOLLOW,
        (
            "stop following|tracking|adding {title}",
            "stop adding new? episodes of|for|from|to {title}",
            "stop keeping me posted",
            "stop keeping me posted on|about|for {title}",
            f"remove|take|delete {{title}} from|off {_MY} coming up",
            "unfollow {title}",
            "stop auto downloading|download of|for? {title}",
            "turn off auto downloading|download of|for? {title}",
            f"remove|take|delete {{title}} from|off {_MY} {_LIST}",
            f"remove|take|delete {{title}} from|off {_MY} {_AUTO}",
        ),
    ),
    (
        Intent.WATCHLIST,
        (
            "coming up",
            f"show? me? {_MY} coming up list|page?",
            "what is on|in coming up",
            "what is being added",
            "what are you adding",
            f"show? me? {_MY} watchlist",
            f"show? me? {_MY} {_AUTO}",
            f"what is on|in {_MY} {_LIST}",
            f"what is on|in {_MY} {_AUTO}",
            f"show? me? {_MY} following list?",
            "what am|do i following|follow",
            "what are|do we following|follow",
            "what is auto downloading",
        ),
    ),
    (
        Intent.FOLLOW,
        (
            f"add {{title}} to {_MY} {_AUTO}",
            f"add {{title}} to {_MY} {_LIST}",
            f"add|put {{title}} to|on|in {_MY} coming up",
            f"put {{title}} on|in {_MY} {_AUTO}",
            f"put {{title}} on|in {_MY} {_LIST}",
            "auto download {title}",
            "start auto downloading|download of|for? {title}",
            "turn on auto downloading|download of|for? {title}",
            "start following {title}",
            "follow|track {title}",
            "download {title} automatically",
            "keep adding {title}",
            "keep adding new? episodes of|for|from|to {title}",
            "add new episodes of|for|from {title}",
        ),
    ),
    (
        Intent.ADD,
        (
            "add",
            f"add to {_MY} library",
            "add {title}",
            f"add|put {{title}} to|in {_MY} library|jellyfin",
        ),
    ),
    (
        Intent.KEEP_POSTED,
        (
            "keep me posted",
            "keep me posted on|about|for {title}",
            "just keep me posted on|about|for {title}",
        ),
    ),
    (
        Intent.PAUSE,
        (
            "pause",
            "pause {title}",
            "pause auto downloading|download of|for? {title}",
            "updates only",
            "updates only for|of|on|about {title}",
            "only updates for|of|on|about {title}",
        ),
    ),
    (
        Intent.RESUME,
        (
            "resume|unpause",
            "resume|unpause {title}",
            "resume|unpause auto downloading|download of|for? {title}",
        ),
    ),
    (
        Intent.CHECK,
        (
            "check now?",
            "check {title} now",
            "check for new episodes of|for {title}",
            "check {title}",
        ),
    ),
    (
        Intent.CAST,
        (
            "cast",
            "who is|are in {title}",
            "who plays|stars|acts in {title}",
            "the? cast of|for|in {title}",
            "actors of|in {title}",
            "{title} cast",
        ),
    ),
    (
        Intent.PERSON,
        (
            "{type} with|starring|featuring|by {person}",
            "anything|everything|something|titles with|starring|by {person}",
            "what {type} is|has {person} in",
            "what {type} has {person} been in",
            "what has {person} been in",
            "actor|actress|director|person {person}",
            "who is {person}",
        ),
    ),
    (
        Intent.TRAILER,
        (
            "the? trailer|trailers|teaser",
            "the? trailer|trailers|teaser for|of|to {title}",
            "show|play|watch|send me? the|a? trailer|teaser for|of|to {title}",
            "{title} trailer|teaser",
            "trailer|teaser {title}",
            "is there a trailer|teaser",
            "is there a trailer|teaser for|of {title}",
        ),
    ),
    (
        Intent.MISSING,
        (
            "what am i missing",
            "what am i missing from|of|in|on {title}",
            "what episodes am i missing from|of|in|on {title}",
            "what episodes of|from {title} am i missing",
            "what is missing from|of|in {title}",
            "missing episodes from|of|in {title}",
            "am i missing any|anything|something episodes? from|of|in {title}",
        ),
    ),
    (
        Intent.EPISODES,
        (
            "episodes",
            "seasons",
            "show|list me? the? episodes|seasons of|for|from {title}",
            "episodes|seasons of|for|from {title}",
            "when is the? next|new episode of {title}",
            "next episode of {title}",
            "when is {title} back|on",
            "{title} episodes",
        ),
    ),
    (
        Intent.CHOOSE,
        (
            "choose",
            "versions",
            "show|list me? the? versions|releases|torrents of|for {title}",
            "versions|releases|torrents of|for {title}",
            "choose|pick a? version|release|torrent of|for {title}",
        ),
    ),
    (
        Intent.REDO,
        (
            "redo {title}",
            "redownload {title}",
            "download {title} again",
            "replace {title}",
            "get a? better|another|different version|copy of {title}",
        ),
    ),
    (Intent.RETRY, ("retry", "retry {title}", "try {title} again")),
    (Intent.DISMISS, ("dismiss", "dismiss {title}")),
    (
        Intent.LIBRARY,
        (
            "library",
            f"{_MY} library",
            f"show me? {_MY} library",
            "what is in|on my|the|our? library|jellyfin",
            "what do i|we have",
            "what {type} do i|we have",
            "what {type} are in|on my|the|our? library|jellyfin",
            "my|our|all {type}",
            "list|show me? my|our|all {type}",
        ),
    ),
    (
        Intent.OWNED,
        (
            "do i|we have|own {title}",
            "do i|we already have {title}",
            "have i|we got {title}",
            "is {title} in|on my|the|our? library|jellyfin",
        ),
    ),
    (
        Intent.DELETE,
        (
            "delete",
            "delete|remove|erase {title} from my|the|our? library|jellyfin",
            "delete|remove|erase {title}",
            "get rid of {title}",
        ),
    ),
    (
        Intent.DONE_WITH,
        (
            "done with {title}",
            "i|we am|are done with {title}",
            "im|were done with {title}",
            "i|we am|are finished with {title}",
            "i|we do not need {title} anymore",
            "i|we do not need {title} any more",
            "i|we dont need {title} any more",
            "i|we dont need {title} anymore",
        ),
    ),
    (
        Intent.JOB,
        (
            "is {title} done|ready|finished|downloaded|downloading|there yet?",
            "did {title} finish|download|work",
            "how is {title} doing|going",
            "how is {title} coming along",
            "status|progress of|for {title}",
            "what happened to|with {title}",
            "when is {title} done|ready|finished",
            "when will {title} be done|ready|finished",
            "stop|cancel downloading {title}",
            "cancel {title}",
        ),
    ),
    (
        Intent.DOWNLOAD,
        (
            "download",
            "download|get|grab|fetch|dl {title}",
            "get|fetch me {title}",
            "i want|need {title}",
        ),
    ),
    (
        Intent.FIND,
        (
            "find|show me? {title}",
            "watch|play {title}",
            "what about {title}",
            "look for|up {title}",
            "do you have|know {title}",
            "what is {title}",
            "tell me about {title}",
            "info|information|details on|about|for {title}",
        ),
    ),
)

# Titles start with these too, so a title that is the whole message wins.
_EVERYDAY = (
    "add all best cancel check find follow get good grab i info is keep look my new pause pick "
    "play popular put remove replace show space start tell the top track try watch what when who"
)
_EVERYDAY_WORDS = frozenset(_EVERYDAY.split())

_LEADING_FILLER = (
    "please",
    "pls",
    "plz",
    "hey",
    "hi",
    "hello",
    "yo",
    "ok",
    "okay",
    "so",
    "bot",
    "can you",
    "could you",
    "would you",
    "will you",
    "can i",
    "can we",
    "i want to",
    "i want you to",
    "i would like to",
    "i need to",
    "lets",
    "just",
)
_TRAILING_FILLER = ("please", "pls", "plz", "thanks", "thank you", "thx", "bot", "for me")

# One written word that reads as two.
_READS_AS = {
    "whats": ("what", "is"),
    "whos": ("who", "is"),
    "hows": ("how", "is"),
    "wheres": ("where", "is"),
    "whens": ("when", "is"),
    "autodownload": ("auto", "download"),
    "autodownloads": ("auto", "downloads"),
    "youre": ("you", "are"),
}
_HYPHENATED = frozenset({"auto-download", "auto-downloads", "auto-downloading", "re-download"})

_RESOLUTIONS = {
    "4k": "4K",
    "uhd": "4K",
    "2160p": "4K",
    "2160": "4K",
    "1080p": "1080p",
    "1080": "1080p",
    "720p": "720p",
    "720": "720p",
}
_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_ORDINALS = {
    **dict.fromkeys(("first", "1st"), 1),
    **dict.fromkeys(("second", "2nd"), 2),
    **dict.fromkeys(("third", "3rd"), 3),
    **dict.fromkeys(("fourth", "4th"), 4),
    **dict.fromkeys(("fifth", "5th"), 5),
    **dict.fromkeys(("sixth", "6th"), 6),
    **dict.fromkeys(("seventh", "7th"), 7),
    **dict.fromkeys(("eighth", "8th"), 8),
    **dict.fromkeys(("ninth", "9th"), 9),
    **dict.fromkeys(("tenth", "10th"), 10),
}
_LAST = -1
_IT = frozenset({"it", "that", "this", "that one", "this one", "that show", "that movie"})
_FIRST_YEAR, _LAST_YEAR = 1900, 2099

_QUOTES = '"“”„'
_EDGE_PUNCTUATION = ".,!?;:()[]"
_SCOPE = re.compile(r"s(\d{1,2})(?:e(\d{1,3}))?")
_SCOPE_CROSS = re.compile(r"(\d{1,2})x(\d{1,3})")
_EPISODE = re.compile(r"e(\d{1,3})")

# Typing mistakes forgiven by the length of the word; shorter words must be exact.
_ONE_MISTAKE_FROM = 5
_TWO_MISTAKES_FROM = 9
_COST_OF_A_MISTAKE = 1


@dataclass(frozen=True)
class _Word:
    raw: str
    """Empty for the second half of a word that reads as two."""
    key: str


@dataclass(frozen=True)
class _Fit:
    title: tuple[_Word, ...] = ()
    person: tuple[_Word, ...] = ()
    media_type: MediaType | None = None
    genre: str | None = None
    known: int = 0
    """Words of the message that belong to the phrase itself."""
    mistakes: int = 0

    @property
    def score(self) -> int:
        """A longer phrase says more: "add x to my watchlsit" is not "add"."""
        return self.known - _COST_OF_A_MISTAKE * self.mistakes


def _words(text: str) -> tuple[_Word, ...]:
    words: list[_Word] = []
    for raw in text.split():
        key = raw.casefold().replace("’", "'").strip(_EDGE_PUNCTUATION).replace("'", "")
        if not key:
            # A lone "?" asks for help; other lone punctuation ("&") stays a word.
            key = raw
        parts = tuple(key.split("-")) if key in _HYPHENATED else _READS_AS.get(key, (key,))
        words.append(_Word(raw, parts[0]))
        words.extend(_Word("", part) for part in parts[1:])
    return tuple(words)


def _raw(words: Sequence[_Word]) -> str:
    return " ".join(word.raw for word in words if word.raw)


def _keys(words: Sequence[_Word]) -> str:
    return " ".join(word.key for word in words)


@lru_cache(maxsize=4096)
def _mistakes(written: str, meant: str) -> int | None:
    """How many typing mistakes make ``written`` out of ``meant``: a missing,
    extra, wrong or swapped letter. None when it is another word."""
    if written == meant:
        return 0
    allowed = 2 if len(meant) >= _TWO_MISTAKES_FROM else int(len(meant) >= _ONE_MISTAKE_FROM)
    # The first letter is rarely the wrong one, and "hollow" is not "follow".
    if not allowed or written[:1] != meant[:1] or abs(len(written) - len(meant)) > allowed:
        return None
    before: list[int] = []
    row = list(range(len(meant) + 1))
    for i, letter in enumerate(written, start=1):
        before, last, row = row, before, [i]
        for j, wanted in enumerate(meant, start=1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (letter != wanted))
            swapped = i > 1 and j > 1 and letter == meant[j - 2] and written[i - 2] == wanted
            if swapped:
                cost = min(cost, last[j - 2] + 1)
            row.append(cost)
    return row[-1] if row[-1] <= allowed else None


def _fit(pattern: Sequence[str], words: Sequence[_Word]) -> Iterator[_Fit]:
    """Every way ``words`` fit the rest of a phrase."""
    if not pattern:
        if not words:
            yield _Fit()
        return
    slot, rest = pattern[0], pattern[1:]
    if slot in ("{title}", "{person}"):
        for end in range(1, len(words) + 1):
            taken = tuple(words[:end])
            for fit in _fit(rest, words[end:]):
                if slot == "{title}":
                    yield replace(fit, title=taken)
                else:
                    yield replace(fit, person=taken)
        return
    if slot == "{type}":
        if words and words[0].key in _TYPES:
            for fit in _fit(rest, words[1:]):
                yield replace(fit, known=fit.known + 1, media_type=_TYPES[words[0].key])
        return
    if slot == "{genre}":
        # "Science fiction" is the only one of two words.
        for size, name in ((1, _keys(words[:1]).replace("-", "")), (2, _keys(words[:2]))):
            genre = _SCIENCE_FICTION if name in ("science fiction", "sci fi") else GENRES.get(name)
            if genre is not None:
                for fit in _fit(rest, words[size:]):
                    yield replace(fit, known=fit.known + size, genre=genre)
        return
    if slot.endswith("?") and len(slot) > 1:
        yield from _fit(rest, words)
        slot = slot[:-1]
    if not words:
        return
    mistakes = min(
        (m for option in slot.split("|") if (m := _mistakes(words[0].key, option)) is not None),
        default=None,
    )
    if mistakes is not None:
        for fit in _fit(rest, words[1:]):
            yield replace(fit, known=fit.known + 1, mistakes=fit.mistakes + mistakes)


_COMPILED = tuple(
    (intent, tuple(phrase.split())) for intent, phrases in PHRASES for phrase in phrases
)


def _best_fit(words: Sequence[_Word]) -> tuple[Intent, _Fit] | None:
    """The phrase that explains most of the message; the first one listed when equal."""
    best: tuple[Intent, _Fit] | None = None
    for intent, pattern in _COMPILED:
        for fit in _fit(pattern, words):
            if best is None or fit.score > best[1].score:
                best = intent, fit
    return best


def _starts_with(words: Sequence[_Word], filler: str) -> bool:
    return _keys(words[: len(filler.split())]) == filler


def _without_filler(words: tuple[_Word, ...]) -> tuple[_Word, ...]:
    """Without the politeness around a request, but never without everything."""
    changed = True
    while changed:
        changed = False
        for filler in _LEADING_FILLER:
            size = len(filler.split())
            if len(words) > size and _starts_with(words, filler):
                words, changed = words[size:], True
        for filler in _TRAILING_FILLER:
            size = len(filler.split())
            if len(words) > size and _keys(words[-size:]) == filler:
                words, changed = words[:-size], True
    return words


def _number(key: str) -> int | None:
    return int(key) if key.isascii() and key.isdecimal() else _NUMBERS.get(key)


def _position(words: Sequence[_Word]) -> int | None:
    """ "1", "#2", "number 3", "the first one", "the last one"."""
    keys = [word.key for word in words]
    if keys and keys[0] in ("the", "number", "option", "nr", "no"):
        keys = keys[1:]
    if len(keys) == 2 and keys[1] == "one":  # noqa: PLR2004
        keys = keys[:1]
    if len(keys) != 1:
        return None
    key = keys[0].removeprefix("#")
    if key == "last":
        return _LAST
    if key in _ORDINALS:
        return _ORDINALS[key]
    # "One" alone reads as a title or a stray word, "1" as a choice.
    return int(key) if key.isascii() and key.isdecimal() else None


type _Scope = tuple[int | None, int | None]


def _scope_at(words: Sequence[_Word]) -> _Scope | None:
    """The season and episode that all of ``words`` say."""
    keys = [word.key for word in words]
    match keys:
        case [one]:
            for pattern in (_SCOPE, _SCOPE_CROSS):
                if found := pattern.fullmatch(one):
                    season, episode = found.groups()
                    return int(season), int(episode) if episode else None
            if found := _EPISODE.fullmatch(one):
                return None, int(found[1])
        case ["season", n] if (season := _number(n)) is not None:
            return season, None
        case ["episode", n] if (episode := _number(n)) is not None:
            return None, episode
        case [first, second]:
            left, right = _SCOPE.fullmatch(first), _EPISODE.fullmatch(second)
            if left and right and not left[2]:
                return int(left[1]), int(right[1])
        case ["season", s, "episode", e]:
            season, episode = _number(s), _number(e)
            if season is not None and episode is not None:
                return season, episode
        case ["episode", e, "of", "season", s]:
            season, episode = _number(s), _number(e)
            if season is not None and episode is not None:
                return season, episode
    return None


_LONGEST_SCOPE = 5


def _split_scope(words: tuple[_Word, ...]) -> tuple[tuple[_Word, ...], _Scope]:
    """ "The bear season 2" and "season 2 of the bear"."""
    for size in range(min(_LONGEST_SCOPE, len(words)), 0, -1):
        scope = _scope_at(words[-size:])
        if scope is not None:
            return words[:-size], scope
        scope = _scope_at(words[:size])
        if scope is not None and _keys(words[size : size + 1]) in ("of", "from"):
            return words[size + 1 :], scope
    return words, (None, None)


_NEW_ONLY = ("new episodes only", "only new episodes", "new ones only", "only new ones")
_FROM_BEGINNING = ("from the beginning", "from the start", "from beginning", "from start")


def _start_at(season: int | None, episode: int | None) -> FollowStart | None:
    if season is None:
        return None
    return FollowStart(mode=FollowStartMode.FROM, season=season, episode=episode or 1)


def _split_start(words: tuple[_Word, ...]) -> tuple[tuple[_Word, ...], FollowStart | None]:
    for endings, mode in (
        (_NEW_ONLY, FollowStartMode.NEW_ONLY),
        (_FROM_BEGINNING, FollowStartMode.BEGINNING),
    ):
        for ending in endings:
            size = len(ending.split())
            if len(words) > size and _keys(words[-size:]) == ending:
                return words[:-size], FollowStart(mode=mode)
    rest, (season, episode) = _split_scope(words)
    if season is not None and len(rest) > 1 and rest[-1].key in ("from", "since"):
        return rest[:-1], _start_at(season, episode)
    return words, None


def _split_resolution(words: tuple[_Word, ...]) -> tuple[tuple[_Word, ...], str | None]:
    """ "Dune in 4k", and "in 4k" alone, which leaves nothing."""
    if not words or words[-1].key not in _RESOLUTIONS:
        return words, None
    resolution, words = _RESOLUTIONS[words[-1].key], words[:-1]
    if words and words[-1].key == "in":
        words = words[:-1]
    return words, resolution


def _title_text(words: Sequence[_Word]) -> str:
    text = _raw(words)
    return text.strip(_EDGE_PUNCTUATION) or text


def _unquoted(text: str) -> str | None:
    """What is between the quotes, when all of the text is in quotes."""
    text = text.strip()
    if len(text) > 2 and text[0] in _QUOTES and text[-1] in _QUOTES:  # noqa: PLR2004
        return text.strip(_QUOTES).strip() or None
    return None


def _wanted(words: tuple[_Word, ...]) -> Wanted:
    text = _raw(words)
    exact = _unquoted(text)
    if exact is not None:
        return Wanted(text=exact, name=exact)
    if _keys(words) in _IT:
        return Wanted(text=text, name=text, refers_back=True)

    whole = words
    # "From season 3 in 4k" and "in 4k from season 3".
    words, resolution = _split_resolution(words)
    words, start = _split_start(words)
    if resolution is None:
        words, resolution = _split_resolution(words)
    if (position := _position(words)) is not None:
        return Wanted(
            text=text,
            name=text,
            position=position,
            is_number=words[-1].key.removeprefix("#").isdecimal(),
            resolution=resolution,
            start=start,
        )
    readings = [_title_text(words)]
    words, (season, episode) = _split_scope(words)
    if not words:
        # "Download season 2": of what was talked about last.
        return Wanted(
            text=text,
            name=text,
            season=season,
            episode=episode,
            resolution=resolution,
            refers_back=True,
        )
    if _keys(words) in _IT:
        return Wanted(
            text=text,
            name=text,
            season=season,
            episode=episode,
            resolution=resolution,
            start=start,
            refers_back=True,
        )
    readings.append(_title_text(words))
    year = None
    found = _number(words[-1].key)
    if len(words) > 1 and found is not None and _FIRST_YEAR <= found <= _LAST_YEAR:
        year, words = found, words[:-1]
    media_type = MediaType.SHOW if season is not None or start is not None else None
    if len(words) > 1 and words[-1].key in ("movie", "film", "show", "series"):
        media_type = media_type or _TYPES[words[-1].key]
        words = words[:-1]
        if len(words) > 1 and words[-1].key == "the":
            words = words[:-1]
    elif len(words) > 2 and _keys(words[:2]) in (  # noqa: PLR2004
        "the movie",
        "the film",
        "the show",
        "the series",
    ):
        media_type = media_type or _TYPES[words[1].key]
        words = words[2:]
    return Wanted(
        text=_raw(whole),
        name=_title_text(words),
        year=year,
        season=season,
        episode=episode,
        resolution=resolution,
        media_type=media_type,
        start=start,
        readings=tuple(dict.fromkeys(readings)),
    )


_BACK = Wanted(text="", name="", refers_back=True)
# A bare word that needs a title means the one talked about last.
_ABOUT_THE_LAST_TITLE = frozenset(
    {
        Intent.CAST,
        Intent.TRAILER,
        Intent.MISSING,
        Intent.EPISODES,
        Intent.CHOOSE,
        Intent.ADD,
        Intent.KEEP_POSTED,
        Intent.DOWNLOAD,
        Intent.PAUSE,
        Intent.UNFOLLOW,
        Intent.RESUME,
        Intent.CHECK,
        Intent.RETRY,
        Intent.DISMISS,
    }
)
_SEARCH_WORDS = ("search for", "search")


def as_title(text: str) -> Request:
    """The message as nothing but a title."""
    return Request(Intent.FIND, text, wanted=Wanted(text=text, name=text, readings=(text,)))


# The new address is taken as it was written: its dots matter.
_TO_ADDRESS = re.compile(
    r"(?P<rest>.+?) (?:to|is|as|=) (?P<address>\S+)(?: (?:please|pls|plz|thanks|thank you))?\W*",
    re.IGNORECASE,
)
_AROUND_ADDRESS = "<>\"'`.,!?"


def understand(text: str) -> Request:
    """What the message asks for; a title when no phrase fits."""
    text = " ".join(text.split())
    exact = _unquoted(text)
    if exact is not None:
        return as_title(exact)
    to = _TO_ADDRESS.fullmatch(text)
    if to is not None:
        before = understand(to["rest"].replace("_", " "))
        if before.intent is Intent.CHANGE_WEBSITE and before.address is None:
            return replace(before, text=text, address=to["address"].strip(_AROUND_ADDRESS))
    everything = _words(text)
    for start in _SEARCH_WORDS:
        size = len(start.split())
        if len(everything) > size and _starts_with(everything, start):
            rest = _raw(everything[size:])
            return as_title(_unquoted(rest) or rest)

    words = _without_filler(everything)
    whole = _wanted(words)
    # "The second one", "season 2", "it": about what was shown last.
    if whole.position is not None or (
        whole.refers_back and (whole.season, whole.episode) != (None, None)
    ):
        return Request(Intent.CHOOSE if whole.resolution else Intent.FIND, text, wanted=whole)

    # With the politeness first: "thank you" is an answer, not an ending.
    found = _best_fit(everything)
    if found is None or found[1].mistakes or found[1].title:
        found = _best_fit(words) or found
    if found is None:
        intent = Intent.CHOOSE if whole.resolution else Intent.FIND
        if words != everything:
            # "Hey Arnold season 2": the politeness may be part of the title.
            readings = dict.fromkeys((*_wanted(everything).readings, *whole.readings))
            whole = replace(whole, readings=tuple(readings))
        return Request(intent, text, wanted=replace(whole, text=text))

    intent, fit = found
    wanted = _wanted(fit.title) if fit.title else None
    if wanted is None and intent in _ABOUT_THE_LAST_TITLE:
        wanted = _BACK
    if wanted is not None and wanted.resolution and intent in (Intent.DOWNLOAD, Intent.FIND):
        intent = Intent.CHOOSE
    if wanted is not None and intent is Intent.FOLLOW and wanted.start is None:
        wanted = replace(wanted, start=_start_at(wanted.season, wanted.episode))
    return Request(
        intent,
        text,
        wanted=wanted,
        person=_raw(fit.person).strip(_EDGE_PUNCTUATION) or None,
        media_type=fit.media_type,
        genre=fit.genre,
        maybe_title=bool(fit.mistakes)
        or (bool(fit.title or fit.person) and words[0].key in _EVERYDAY_WORDS),
    )
