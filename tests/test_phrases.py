"""What messages mean. Every example of the spec is here."""

import pytest
from medialab_contracts import FollowStartMode, MediaType

from medialab_bot.phrases import PHRASES, Intent, understand

I = Intent  # noqa: E741

WITH_TITLE = [
    ("find dune 2021", I.FIND, "dune"),
    ("who is in dune", I.CAST, "dune"),
    ("who's in dune?", I.CAST, "dune"),
    ("cast of the bear", I.CAST, "the bear"),
    ("trailer for dune", I.TRAILER, "dune"),
    ("dune trailer", I.TRAILER, "dune"),
    ("download dune", I.DOWNLOAD, "dune"),
    ("Download Dune", I.DOWNLOAD, "Dune"),
    ("donwload dune pls", I.DOWNLOAD, "dune"),
    ("dowload dune", I.DOWNLOAD, "dune"),
    ("hey bot can you download dune for me please", I.DOWNLOAD, "dune"),
    ("get dune", I.DOWNLOAD, "dune"),
    ("dune in 4k", I.CHOOSE, "dune"),
    ("download dune 4k", I.CHOOSE, "dune"),
    ("show me versions of dune", I.CHOOSE, "dune"),
    ("add dune to auto download", I.FOLLOW, "dune"),
    ("add dune to auto-download", I.FOLLOW, "dune"),
    ("add the bear to my watchlist", I.FOLLOW, "the bear"),
    ("add the bear to my watchlsit", I.FOLLOW, "the bear"),
    ("auto download dune", I.FOLLOW, "dune"),
    ("autodownload dune", I.FOLLOW, "dune"),
    ("follow the bear", I.FOLLOW, "the bear"),
    ("add dune", I.ADD, "dune"),
    ("add dune to the library", I.ADD, "dune"),
    ("add dune to library", I.ADD, "dune"),
    ("can you add dune please", I.ADD, "dune"),
    ("keep adding the bear", I.FOLLOW, "the bear"),
    ("keep adding new episodes of the bear", I.FOLLOW, "the bear"),
    ("stop adding the bear", I.UNFOLLOW, "the bear"),
    ("stop adding new episodes of the bear", I.UNFOLLOW, "the bear"),
    ("stop keeping me posted about dune", I.UNFOLLOW, "dune"),
    ("remove dune from coming up", I.UNFOLLOW, "dune"),
    ("keep me posted about dune", I.KEEP_POSTED, "dune"),
    ("just keep me posted on dune", I.KEEP_POSTED, "dune"),
    ("pause the bear", I.PAUSE, "the bear"),
    ("updates only for the bear", I.PAUSE, "the bear"),
    ("add the bear to coming up", I.FOLLOW, "the bear"),
    ("put the bear on coming up", I.FOLLOW, "the bear"),
    ("only updates about the bear", I.PAUSE, "the bear"),
    ("download the bear automatically", I.FOLLOW, "the bear"),
    ("resume the bear", I.RESUME, "the bear"),
    ("check the bear now", I.CHECK, "the bear"),
    ("stop following the bear", I.UNFOLLOW, "the bear"),
    ("remove the bear from my watchlist", I.UNFOLLOW, "the bear"),
    ("episodes of the bear", I.EPISODES, "the bear"),
    ("when is the next episode of the bear", I.EPISODES, "the bear"),
    ("what am I missing from the bear", I.MISSING, "the bear"),
    ("is dune done", I.JOB, "dune"),
    ("is dune done yet?", I.JOB, "dune"),
    ("retry dune", I.RETRY, "dune"),
    ("done with dune", I.DONE_WITH, "dune"),
    ("we're done with the bear", I.DONE_WITH, "the bear"),
    ("I'm done with dune", I.DONE_WITH, "dune"),
    ("we don't need dune anymore", I.DONE_WITH, "dune"),
    ("I don't need the bear any more", I.DONE_WITH, "the bear"),
    ("dismiss dune", I.DISMISS, "dune"),
    ("redo dune", I.REDO, "dune"),
    ("do I have dune", I.OWNED, "dune"),
    ("is dune in my library?", I.OWNED, "dune"),
    ("delete dune", I.DELETE, "dune"),
    ("delet dune", I.DELETE, "dune"),
    ("remove dune", I.DELETE, "dune"),
    ("add dune to the auto-download list", I.FOLLOW, "dune"),
    ("i want to watch dune", I.FIND, "dune"),
    ("is there a trailer for dune", I.TRAILER, "dune"),
]

WITHOUT_TITLE = [
    ("what's popular", I.POPULAR),
    ("whats popular right now", I.POPULAR),
    ("popular horror movies", I.POPULAR),
    ("new shows", I.POPULAR),
    ("my watchlist", I.WATCHLIST),
    ("watchlist", I.WATCHLIST),
    ("following", I.WATCHLIST),
    ("my following list", I.WATCHLIST),
    ("what am i following", I.WATCHLIST),
    ("what do I follow?", I.WATCHLIST),
    ("coming up", I.WATCHLIST),
    ("show me the coming up list", I.WATCHLIST),
    ("what's being added", I.WATCHLIST),
    ("upcoming", I.UPCOMING),
    ("what's upcoming", I.UPCOMING),
    ("whats coming up?", I.UPCOMING),
    ("what is coming out soon", I.UPCOMING),
    ("upcoming shows", I.UPCOMING),
    ("release dates", I.UPCOMING),
    ("what's downloading", I.TRANSFERS),
    ("whats downlaoding", I.TRANSFERS),
    ("what failed", I.FAILED),
    ("attention", I.ATTENTION),
    ("what needs attention?", I.ATTENTION),
    ("what needs me", I.ATTENTION),
    ("needs attention", I.ATTENTION),
    ("jobs", I.JOBS),
    ("what movies do I have", I.LIBRARY),
    ("library", I.LIBRARY),
    ("how much space is left", I.STORAGE),
    ("how much space do we have left?", I.STORAGE),
    ("stop seeding", I.STOP_SEEDING),
    ("messages on", I.MESSAGES_ON),
    ("turn off notifications", I.MESSAGES_OFF),
    ("clear", I.CLEAR_CHAT),
    ("clear chat", I.CLEAR_CHAT),
    ("clear all messages", I.CLEAR_CHAT),
    ("clear all of the private messages please", I.CLEAR_CHAT),
    ("delete all your messages", I.CLEAR_CHAT),
    ("delete messages", I.CLEAR_CHAT),
    ("delete your messages", I.CLEAR_CHAT),
    ("menu", I.MENU),
    ("hi", I.MENU),
    ("hello!", I.MENU),
    ("help", I.HELP),
    ("?", I.HELP),
    ("what can you do?", I.HELP),
    ("cancel", I.CANCEL),
    ("never mind", I.CANCEL),
    ("yes", I.YES),
    ("ok", I.YES),
    ("yes please", I.YES),
    ("thanks", I.THANKS),
    ("thank you", I.THANKS),
    ("ok thanks", I.THANKS),
    ("sorry", I.SORRY),
    ("how are you", I.HOW_ARE_YOU),
    ("how's it going?", I.HOW_ARE_YOU),
    ("tell me a joke", I.JOKE),
    ("who are you", I.WHO_ARE_YOU),
    ("good night", I.GOODBYE),
    ("link", I.WEBSITE),
    ("what's the link to the website?", I.WEBSITE),
    ("can you give me the link for the web ui", I.WEBSITE),
    ("website", I.WEBSITE),
]

# Real titles. None is read as a command, or the whole message is tried as a
# title first and the answer offers to search for it.
TITLES = [
    "dune",
    "Up",
    "It",
    "F1",
    "1917",
    "2012",
    "Get Out",
    "Get Shorty",
    "Stop Making Sense",
    "Delete Me",
    "Thank You for Smoking",
    "Find Me Guilty",
    "Follow Me",
    "Hollow Man",
    "Remote Control",
    "Match Point",
    "The Menu",
    "Yes Man",
    "Yes, God, Yes",
    "Sorry to Bother You",
    "Sorry We Missed You",
    "Hello, Dolly!",
    "Hey Arnold!",
    "Help!",
    "The Help",
    "What We Do in the Shadows",
    "What Is a Woman?",
    "What Happened to Monday",
    "Who Is America?",
    "How to Train Your Dragon",
    "How I Met Your Mother",
    "Open Season 2",
    "Blade Runner 2049",
    "Wonder Woman 1984",
    "Top Gun",
    "New Girl",
    "Best in Show",
    "Popular",
    "Scary Movie",
    "The Truman Show",
    "The Lego Movie",
    "The Last One",
    "First Man",
    "Second Act",
    "Can You Ever Forgive Me?",
    "Just Go with It",
    "I Want to Eat Your Pancreas",
    "Good Night, and Good Luck.",
    "Pause",
    "Jobs",
    "Cast Away",
    "Trailer Park Boys",
    "Space Jam",
    "My Neighbor Totoro",
    "Add Venom",
    "Remove the Stain",
    "Is It Cake?",
]


@pytest.mark.parametrize(("text", "intent", "name"), WITH_TITLE)
def test_a_command_with_a_title(text, intent, name) -> None:
    request = understand(text)
    assert request.intent is intent
    assert request.wanted is not None
    assert request.wanted.name == name


@pytest.mark.parametrize(("text", "intent"), WITHOUT_TITLE)
def test_a_command_without_a_title(text, intent) -> None:
    assert understand(text).intent is intent


@pytest.mark.parametrize("title", TITLES)
def test_a_real_title_can_always_be_found(title) -> None:
    request = understand(title)
    # The chat offers to search for ``text`` under every command.
    assert request.text == title
    if request.intent is Intent.FIND and request.wanted.position is None:
        assert request.wanted.text == title or request.wanted.refers_back or request.maybe_title


@pytest.mark.parametrize("title", ["Hollow Man", "Match Point", "Open Season 2", "Scary Movie"])
def test_another_word_is_not_a_typing_mistake(title) -> None:
    request = understand(title)
    assert request.intent is Intent.FIND
    assert request.wanted.text == title


@pytest.mark.parametrize("title", ["Get Out", "Follow Me", "Find Me Guilty", "Remote Control"])
def test_everyday_words_and_mistakes_let_the_title_win(title) -> None:
    request = understand(title)
    assert request.maybe_title or request.intent is Intent.FIND


@pytest.mark.parametrize(
    "text", ['"get out"', "“get out”", "search get out", 'search "get out"', "search for get out"]
)
def test_quotes_and_search_always_mean_a_title(text) -> None:
    request = understand(text)
    assert request.intent is Intent.FIND
    assert request.wanted.text == request.wanted.name == "get out"


@pytest.mark.parametrize(
    ("text", "season", "episode"),
    [
        ("the bear s02e05", 2, 5),
        ("the bear S2 E5", 2, 5),
        ("the bear 2x05", 2, 5),
        ("the bear season 2", 2, None),
        ("the bear season two", 2, None),
        ("the bear season 2 episode 5", 2, 5),
        ("season 2 of the bear", 2, None),
        ("episode 5 of season 2 of the bear", 2, 5),
        ("download the bear season 2", 2, None),
        ("delete the bear season 2", 2, None),
    ],
)
def test_seasons_and_episodes(text, season, episode) -> None:
    wanted = understand(text).wanted
    assert (wanted.name, wanted.season, wanted.episode) == ("the bear", season, episode)
    assert wanted.media_type is MediaType.SHOW


@pytest.mark.parametrize(
    ("text", "mode", "season", "episode"),
    [
        ("follow the bear", None, None, None),
        ("follow the bear from season 3", FollowStartMode.FROM, 3, 1),
        ("follow the bear from s03e04", FollowStartMode.FROM, 3, 4),
        ("follow the bear from the beginning", FollowStartMode.BEGINNING, None, None),
        ("follow the bear new episodes only", FollowStartMode.NEW_ONLY, None, None),
    ],
)
def test_where_auto_download_starts(text, mode, season, episode) -> None:
    wanted = understand(text).wanted
    assert wanted.name == "the bear"
    assert (wanted.start.mode if wanted.start else None) is mode
    if wanted.start:
        assert (wanted.start.season, wanted.start.episode) == (season, episode)


def test_year_resolution_and_kind() -> None:
    wanted = understand("find dune 2021").wanted
    assert (wanted.name, wanted.year, wanted.text) == ("dune", 2021, "dune 2021")
    assert understand("dune in 4k").wanted.resolution == "4K"
    assert understand("dune the movie").wanted.media_type is MediaType.MOVIE
    assert understand("dune the movie").wanted.name == "dune"


@pytest.mark.parametrize(
    ("text", "position"),
    [
        ("1", 1),
        ("#2", 2),
        ("number 3", 3),
        ("the first one", 1),
        ("second one", 2),
        ("the 3rd one", 3),
        ("the last one", -1),
    ],
)
def test_one_of_the_list(text, position) -> None:
    request = understand(text)
    assert request.intent is Intent.FIND
    assert request.wanted.position == position


def test_a_command_about_one_of_the_list() -> None:
    request = understand("follow the second one")
    assert (request.intent, request.wanted.position) == (Intent.FOLLOW, 2)


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("download it", I.DOWNLOAD),
        ("follow it", I.FOLLOW),
        ("follow it from season 2", I.FOLLOW),
        ("trailer", I.TRAILER),
        ("delete that", I.DELETE),
        ("pause", I.PAUSE),
        ("stop keeping me posted", I.UNFOLLOW),
        ("season 2", I.FIND),
        ("download season 2", I.DOWNLOAD),
        ("episode 5", I.FIND),
        ("is it done", I.JOB),
        ("do I have it", I.OWNED),
    ],
)
def test_about_the_last_title(text, intent) -> None:
    request = understand(text)
    assert request.intent is intent
    assert request.wanted.refers_back


@pytest.mark.parametrize(
    ("text", "media_type", "person"),
    [
        ("movies with zendaya", MediaType.MOVIE, "zendaya"),
        ("shows with Pedro Pascal", MediaType.SHOW, "Pedro Pascal"),
        ("anything with zendaya", None, "zendaya"),
        ("who is zendaya?", None, "zendaya"),
    ],
)
def test_people(text, media_type, person) -> None:
    request = understand(text)
    assert (request.intent, request.media_type, request.person) == (I.PERSON, media_type, person)


@pytest.mark.parametrize(
    ("text", "media_type", "genre"),
    [
        ("popular horror movies", MediaType.MOVIE, "horror"),
        ("popular sci-fi shows", MediaType.SHOW, "sci"),
        ("science fiction movies", MediaType.MOVIE, "sci"),
        ("new shows", MediaType.SHOW, None),
        ("what's popular", None, None),
    ],
)
def test_genres(text, media_type, genre) -> None:
    request = understand(text)
    assert (request.media_type, request.genre) == (media_type, genre)


def test_every_phrase_can_be_reached() -> None:
    """A phrase that an earlier one always takes is dead weight or a mistake."""
    fillers = {"{title}": "zorro", "{person}": "zorro", "{type}": "movies", "{genre}": "horror"}
    for intent, phrases in PHRASES:
        for phrase in phrases:
            words = [
                fillers.get(slot, slot if slot == "?" else slot.split("|")[0].rstrip("?"))
                for slot in phrase.split()
                if slot == "?" or slot in fillers or not slot.endswith("?")
            ]
            text = " ".join(words)
            assert understand(text).intent is intent, (phrase, text)


def test_odd_input_is_harmless() -> None:
    for text in ("&", "!!!", '"', '""', "👍", "a" * 100, "- - -", "s99999", "the", "from season 2"):
        assert understand(text).text == text
