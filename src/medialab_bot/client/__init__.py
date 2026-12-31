from medialab_bot.client._asking import RefusedError, answer_for
from medialab_bot.client._attention import _AttentionMixin
from medialab_bot.client._discover import _DiscoverMixin
from medialab_bot.client._jobs import _JobsMixin
from medialab_bot.client._library import _LibraryMixin
from medialab_bot.client._notices import _NoticesMixin
from medialab_bot.client._people import _PeopleMixin
from medialab_bot.client._settings import _SettingsMixin
from medialab_bot.client._status import _StatusMixin
from medialab_bot.client._titles import _TitlesMixin
from medialab_bot.client._tmdb import _TmdbMixin
from medialab_bot.client._torrents import _TorrentsMixin
from medialab_bot.client._watchlist import _WatchlistMixin

__all__ = ["OrchestratorClient", "RefusedError", "answer_for"]


class OrchestratorClient(
    _TmdbMixin,
    _TitlesMixin,
    _TorrentsMixin,
    _StatusMixin,
    _JobsMixin,
    _AttentionMixin,
    _DiscoverMixin,
    _WatchlistMixin,
    _LibraryMixin,
    _SettingsMixin,
    _PeopleMixin,
    _NoticesMixin,
):
    """The bot's single downstream dependency: the medialab-orchestrator gateway."""
