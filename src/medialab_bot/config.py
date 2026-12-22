from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    discord_token: str
    discord_guild_id: int

    # The bot's single downstream dependency: the medialab-orchestrator gateway.
    # It no longer holds torrent-downloader/jellyfin URLs or keys, nor any
    # save-path config - placement and fan-out live behind the gateway.
    orchestrator_url: str
    orchestrator_api_key: str

    select_max_results: int = 25
    torrent_results_per_resolution: int = 5
    torrent_search_timeout_seconds: float = 30.0
    log_level: str = "INFO"

    # How often waiting media-ready messages are collected from the gateway.
    notice_poll_seconds: float = Field(default=30.0, gt=0)

    # Discord login retry. Connection and DNS failures at startup are retried
    # with capped exponential backoff instead of exiting the process.
    login_max_attempts: int = 10
    login_backoff_base_seconds: float = 2.0
    login_backoff_max_seconds: float = 60.0
