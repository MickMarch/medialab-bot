from medialab_contracts import FollowLevel

DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH = 100
DISCORD_SELECT_MAX_OPTIONS = 25
DISCORD_EMBED_MAX_FIELDS = 25
DISCORD_EMBED_MAX_FIELD_LENGTH = 1024
DISCORD_EMBED_MAX_LENGTH = 6000
DISCORD_BUTTON_MAX_LABEL_LENGTH = 80
DISCORD_MESSAGE_MAX_LENGTH = 2000
DISCORD_EMBED_MAX_DESCRIPTION_LENGTH = 4096
DISCORD_EMBED_MAX_TITLE_LENGTH = 256

# Discord sends it with or without the invisible "show as emoji" character.
TRASH_EMOJI = frozenset({"\N{WASTEBASKET}", "\N{WASTEBASKET}\N{VARIATION SELECTOR-16}"})

# Gateway error codes whose detail is written for the user and shown as it is.
# Every other code keeps the generic message.
SOURCE_UNREACHABLE_CODE = "SOURCE_UNREACHABLE"
TMDB_UNAVAILABLE_CODE = "TMDB_UNAVAILABLE"
# The movie is in the library already: the user keeps both or replaces it.
COPY_IN_LIBRARY_CODE = "COPY_IN_LIBRARY"
ALREADY_DOWNLOADED_CODE = "ALREADY_DOWNLOADED"
COPY_NOT_REPLACEABLE_CODE = "COPY_NOT_REPLACEABLE"
SHOWN_ERROR_CODES = frozenset(
    {
        SOURCE_UNREACHABLE_CODE,
        TMDB_UNAVAILABLE_CODE,
        ALREADY_DOWNLOADED_CODE,
        COPY_NOT_REPLACEABLE_CODE,
    }
)

# The words of the web UI; the table is in docs/specs/household.md of the workspace.
ADD_LABEL = "Add to Library"
ADD_MORE_LABEL = "Add more of it"
CHOOSE_LABEL = "Choose a version"
"""Opens the list of versions."""
KEEP_POSTED_LABEL = "Just keep me posted"
COMING_UP = "Coming Up"

IN_LIBRARY_MARKER = "ready to watch"
# Jobs that still bring something. A failed one is no reason not to try again.
RUNNING_JOB_STATUSES = frozenset(
    {"DOWNLOAD_SUBMITTED", "DOWNLOADING", "STOP_SEEDING", "RESOLVE_META", "RENAME", "SCAN"}
)
ADDING_TEXT = "adding"
LOOKING_TEXT = "looking for a good copy"
WAITS_FOR_ADMIN_TEXT = "waits for an admin"
UPDATES_MARKER = "keeping you posted"
FOLLOW_MARKERS = {
    FollowLevel.DOWNLOAD: "coming up",
    FollowLevel.UPDATES: UPDATES_MARKER,
}

# The gateway searches, and searches again for a lower resolution.
BEST_DOWNLOAD_TIMEOUT_SECONDS = 180.0
