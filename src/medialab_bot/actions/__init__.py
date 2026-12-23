"""What an approved person can do; the menu and typed messages lead here."""

from medialab_bot.actions.delete import DeleteActions
from medialab_bot.actions.discover import DiscoverActions
from medialab_bot.actions.jobs import JobsActions
from medialab_bot.actions.messages import MessagesActions
from medialab_bot.actions.search import SearchActions
from medialab_bot.actions.status import StatusActions
from medialab_bot.client import OrchestratorClient
from medialab_bot.config import AppConfig
from medialab_bot.views.menu import OpenMenuButton


class Actions:
    def __init__(self, client: OrchestratorClient, config: AppConfig) -> None:
        self.search = SearchActions(client, config, lambda: OpenMenuButton(self))
        self.status = StatusActions(client)
        self.jobs = JobsActions(client)
        self.delete = DeleteActions(client)
        self.discover = DiscoverActions(client, config)
        self.messages = MessagesActions(client)
