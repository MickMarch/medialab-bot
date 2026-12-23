from medialab_contracts import WatchlistKind

DISCORD_SELECT_OPTION_MAX_LABEL_LENGTH = 100
DISCORD_SELECT_MAX_OPTIONS = 25
DISCORD_EMBED_MAX_FIELDS = 25
DISCORD_AUTOCOMPLETE_MAX_CHOICES = 25

# Gateway error codes whose detail is shown as-is: the request was fine and a
# retry may succeed. Every other code keeps the generic message.
SOURCE_UNREACHABLE_CODE = "SOURCE_UNREACHABLE"
TMDB_UNAVAILABLE_CODE = "TMDB_UNAVAILABLE"
# The movie is in the library already: the user keeps both or replaces it.
COPY_IN_LIBRARY_CODE = "COPY_IN_LIBRARY"
RETRYABLE_ERROR_CODES = frozenset({SOURCE_UNREACHABLE_CODE, TMDB_UNAVAILABLE_CODE})

IN_LIBRARY_MARKER = "in Jellyfin"
PAUSED_MARKER = "paused"
AUTO_MARKER = "auto"
WATCHLIST_MARKERS = {
    WatchlistKind.SAVED: PAUSED_MARKER,
    WatchlistKind.FOLLOWING: AUTO_MARKER,
}
