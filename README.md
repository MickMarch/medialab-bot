# medialab-bot

Private Discord UI for the [medialab](https://github.com/MickMarch/medialab)
suite. A thin UI layer: it talks to exactly one service, the
medialab-orchestrator gateway, and holds no business logic or server-side
state.

```
Discord user
    | private message, buttons
medialab-bot (discord.py)
    | HTTP + X-API-Key
medialab-orchestrator (gateway) --> torrent-downloader, medialab-jellyfin
```

## Setup

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), a running
orchestrator, and a bot token from the
[Discord Developer Portal](https://discord.com/developers/applications).

```bash
uv sync --dev
cp .env.example .env     # then fill in the values
uv run medialab-bot
```

`.env.example` documents every variable. The bot needs the token, the id of the
server it lives in, and the orchestrator URL + key.

In the Developer Portal: turn **Public Bot** off, leave the privileged intents
off, and leave the description empty (it is public, like the name and picture).
Invite the bot with the OAuth2 scope `bot` and the permissions `Send Messages`,
`Embed Links`. It needs a server in common with everyone who writes to it.

The bot runs as a container from the workspace `docker-compose.yml`; see the
[workspace README](../README.md).

## Who may use it

Only people approved in the web UI, under Settings > Discord people. A person
writes anything to the bot in a private message, appears there, and is let in
with **Approve**; the bot then says hello. The first person is approved the same
way. **Remove** takes effect at their next message or button press.

Everyone else, and everyone inside a server, gets one of about 100 rude lines
that say nothing about what the bot does, at most one per person every 10
seconds. The bot registers no commands, because Discord shows a bot's commands to
everyone who shares a server with it.

When the gateway does not answer, the last list it gave counts.

## What you can write

| Write | What happens | Gateway routes used |
|---|---|---|
| A title | TMDB search (options marked `in Jellyfin` / `auto` / `paused`), then title (shown with its poster) -> (season/episode scope for shows) -> torrent pick -> download. A movie that is in the library already asks **Keep both** or **Replace**. | `GET /search/tmdb`, `GET /search/tmdb/{movie\|show}/{id}`, `GET /search/torrents`, `POST /download` |
| `menu`, `help`, `hi`, `hello`, `hey`, `start`, `?`, or anything that starts with `/` | The menu | none |

## The menu

| Button | Description | Gateway routes used |
|---|---|---|
| Popular | Movies or shows, then trending titles (top `SELECT_MAX_RESULTS`), optionally one genre. Pick one to see its poster and overview, then **Download**, or **Auto-download** / **Stop auto-download** (one tap with the defaults: new episodes only for a show, the home release for a movie, at 1080p). | `GET /discover/{movie\|show}`, `GET /discover/{movie\|show}/genres`, `PUT /watchlist/{movie\|show}/{id}`, `DELETE /watchlist/{movie\|show}/{id}`, `PUT /watchlist/{movie\|show}/{id}/follow` |
| Watchlist | Everything that downloads automatically: movies, shows or both. Other controls are web only. | `GET /watchlist` and the routes above |
| Downloads | Live transfers merged with pipeline job rows. | `GET /transfers` |
| Jobs | Latest, downloading, needing attention, failed or done. Retry and Dismiss for those that failed or need attention. | `GET /jobs`, `POST /jobs/{id}/retry`, `POST /jobs/{id}/dismiss` |
| Storage | Disk usage. | `GET /storage` |
| Stop seeding | Pause every completed (seeding) torrent; downloads untouched. | `POST /transfers/stop-seeding` |
| Delete | Undo a download at any stage. Pick it, review the exact paths, press the red Delete button (60 s). Nothing is touched before that button. | `GET /jobs`, `GET /jobs/{id}/deletion-plan`, `DELETE /jobs/{id}` |
| Messages on/off | Private messages when new media is ready. | `PUT /notices/recipients/{id}`, `DELETE /notices/recipients/{id}` |

The menu works for good, also after a restart. Other buttons stop working after
an hour or a restart; open the menu again. Runtime settings are changed in the
web UI.

All routes are under `/api/v1` on the orchestrator. Rate-limit `429`s carry
`Retry-After` and are surfaced to the user. Startup logs the gateway's
aggregated health (`GET /health`). After login the bot reports its Discord token
state to the gateway (`POST /credentials/discord_token`), the one credential the
workers cannot check; a refused token is reported as `invalid` before the process
exits.

Deferred: similar titles (awaits a TMDB passthrough on the gateway);
raw torrent search without TMDB (tracked as
[MickMarch/medialab#26](https://github.com/MickMarch/medialab/issues/26)).

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy src
```

Standards, workflow and release process: [workspace CLAUDE.md](../CLAUDE.md).
Code-local notes: [CLAUDE.md](CLAUDE.md).
