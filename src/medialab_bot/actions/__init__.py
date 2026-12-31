"""What an approved person can do; the menu, buttons and messages lead here.

Every job answers through a ``Reply``, so it does not matter how it was asked."""

from medialab_bot.actions.attention import AttentionActions
from medialab_bot.actions.chat import ChatActions
from medialab_bot.actions.discover import DiscoverActions
from medialab_bot.actions.downloads import DownloadActions
from medialab_bot.actions.episodes import EpisodeActions
from medialab_bot.actions.jobs import JobActions
from medialab_bot.actions.library import LibraryActions
from medialab_bot.actions.people import PeopleActions
from medialab_bot.actions.status import StatusActions
from medialab_bot.actions.titles import TitleActions
from medialab_bot.actions.watchlist import WatchlistActions
from medialab_bot.client import OrchestratorClient
from medialab_bot.config import AppConfig


class Actions:
    def __init__(self, client: OrchestratorClient, config: AppConfig) -> None:
        self.client = client
        self.config = config
        self.titles = TitleActions(self)
        self.people = PeopleActions(self)
        self.downloads = DownloadActions(self)
        self.discover = DiscoverActions(self)
        self.watchlist = WatchlistActions(self)
        self.episodes = EpisodeActions(self)
        self.jobs = JobActions(self)
        self.attention = AttentionActions(self)
        self.library = LibraryActions(self)
        self.status = StatusActions(self)
        self.chat = ChatActions(self)
