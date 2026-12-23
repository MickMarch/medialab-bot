# CLAUDE.md - medialab-bot

Workspace rules, conventions, standards and workflow live in the root
[`medialab/CLAUDE.md`](../CLAUDE.md); it is the authority when anything here
disagrees. This file holds only what is specific to this code.

## Commands

```bash
uv sync --dev
uv run medialab-bot
uv run pytest
uv run pytest tests/actions/test_search.py::test_torrent_select_options_sorted_descending_by_seeders
```

## Config

`.env.example` is the authoritative variable list; `config.py` holds the
defaults. The bot has exactly one downstream: `ORCHESTRATOR_URL` +
`ORCHESTRATOR_API_KEY`. No placement or save-path config belongs here.

## Architecture

Thin UI layer over the medialab-orchestrator gateway. No business logic, no
server-side session: multi-step state lives in Discord message components.
What people can write and press, and the gateway routes used: [README](README.md).

**Access:** no commands are registered, ever: Discord lists them to everyone who
shares a server with the bot. Every message passes `Door` through `Conversation`,
and every button press through `PrivateView.interaction_check`, so every view
must extend `PrivateView` (a test enforces it). A brush-off must not hint at what
the bot is for, that some people have access, or that anyone runs it.

**Download flow (the only one):**
1. A typed title -> `GET /search/tmdb`, embed + Select. Each option
   carries `tmdb_id` + media type.
2. Pick a title. Movie -> `GET /search/torrents` directly. Show -> fetch the
   season list (`GET /search/tmdb/show/{id}`), present the scope picker
   (whole series / season / episode), pass `season`/`episode` into the
   torrent search.
3. Pick a torrent -> `POST /download` with `{source_url, media_type, tmdb_id}`.
   The gateway requires all three and does no title guessing. The returned
   job id is shown so the user can find it under Jobs.

TMDB says `movie`/`tv`; the suite says `movie`/`show`. `media.from_tmdb_media_type`
maps at that boundary.

The client (`client/`) deserializes every gateway response into Pydantic
models in `schemas/` (shared shapes re-exported from `medialab-contracts`).
Actions receive typed objects, never dicts. `main.py` stays thin: login and
aggregated startup health.

## Module layout

```
src/medialab_bot/
├── main.py        entrypoint, login, startup health log
├── bot.py         MedialabBot: the wiring, and the removal of registered commands
├── door.py        Door: who the bot talks to; the gateway's list, or the last one it gave
├── brush_off.py   the rude lines, no repeats, one per person per cooldown
├── conversation.py what to do with a message: title search, menu, brush-off
├── config.py      AppConfig (pydantic-settings)
├── constants.py   Discord limits and other named values
├── format.py      presentation helpers (sizes, ETA, progress bar)
├── startup.py     bounded retry with backoff around the Discord login
├── delivery.py    sends one private message and classifies the result: sent, refused, try again
├── media.py       TMDB media type -> contracts MediaType
├── client/        OrchestratorClient as mixins: _base (GET/POST/parse), _tmdb,
│                  _torrents (search + download), _status (health/transfers/storage), _jobs,
│                  _discover (discover, genres, watchlist, follow), _people (who may use the bot),
│                  _notices (media-ready messages and who gets them)
├── schemas/       tmdb, torrents, transfers, jobs, system, downloads, actions, deletion, errors
├── actions/       search, status (downloads, storage, stop seeding), jobs, delete,
│                  discover (popular, watchlist), messages (on, off); `Actions` holds them all
├── cogs/          notifications (the loop that delivers waiting messages and refreshes the list)
├── views/         base (PrivateView), menu, tmdb (TmdbSelectMenu), scope (season/episode pickers),
│                  torrent (TorrentSelectMenu + run_torrent_search), jobs (JobRetryView: retry or
│                  dismiss a flagged job),
│                  delete (DeleteSelectView -> DeleteConfirmView),
│                  discover (TitlePickView -> TitleActionView)
└── embeds.py      embed builders

tests/
├── conftest.py    mock client + mock interactions
├── helpers.py
├── actions/       one file per action, and the pickers (test_scope)
├── test_door.py test_brush_off.py test_conversation.py test_bot.py
├── test_client.py test_schemas.py test_embeds.py test_media.py
└── cogs/          test_notifications
```

## Testing patterns

- Mock `OrchestratorClient` (the class) in action tests, never `httpx`. Only
  `test_client.py` mocks `httpx.AsyncClient`.
- Test Discord interactions by constructing `discord.Interaction` mocks
  (`tests/conftest.py`).
- The torrent search pattern is `Title YYYY`, never `Title (YYYY)`;
  parentheses appear only in display strings. Keep that when touching
  `run_torrent_search`.
