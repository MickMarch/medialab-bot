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

ONE_TAP_LABEL = "1-tap Download"
CHOOSE_LABEL = "Download..."
"""Opens the list of versions."""

IN_LIBRARY_MARKER = "in Jellyfin"
UPDATES_MARKER = "updates only"
FOLLOW_MARKERS = {
    FollowLevel.DOWNLOAD: "following",
    FollowLevel.UPDATES: f"following, {UPDATES_MARKER}",
}
