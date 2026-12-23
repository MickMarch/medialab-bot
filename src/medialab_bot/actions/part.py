"""What every group of jobs has: the gateway, the settings, and the other groups."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from medialab_bot.titles import Title
from medialab_bot.views.base import Reply

if TYPE_CHECKING:
    from medialab_bot.actions import Actions

NO_ANSWER_MESSAGE = "medialab does not answer right now. Try again in a moment."

type TitleAct = Callable[[Reply, Title], Awaitable[None]]


class Part:
    def __init__(self, actions: "Actions") -> None:
        self._actions = actions
        self._client = actions.client
        self._config = actions.config
