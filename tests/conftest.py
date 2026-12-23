from unittest.mock import MagicMock

import pytest

from tests.chat.gateway import make_gateway
from tests.chat.person import Person


@pytest.fixture
def mock_client() -> MagicMock:
    return make_gateway()


@pytest.fixture
def mock_config() -> MagicMock:
    config = MagicMock()
    config.select_max_results = 25
    config.torrent_results_per_resolution = 5
    return config


@pytest.fixture
def mick(mock_client, mock_config) -> Person:
    """An approved person in a private chat with the bot."""
    return Person(mock_client, mock_config)
