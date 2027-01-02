# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.37.0] - 2027-01-01

### Added

- `attention`: what is stuck for the same reason is one message, with one button for all of it or one by one (MickMarch/medialab#286).
- `attention`, for an admin: **Other options** searches again with lower quality or fewer sharers, and shows what was found before anything starts (MickMarch/medialab#286).

## [2.36.0] - 2027-01-01

### Added

- A message that says more than an earlier one takes its place, such as the next episode of a season (MickMarch/medialab#299).

## [2.35.0] - 2026-12-31

### Added

- A download that nobody shares has "Keep waiting" among its buttons under `attention` (MickMarch/medialab#280).

## [2.34.0] - 2026-12-31

### Added

- A show that shares its name with another has its country beside the year (MickMarch/medialab#274).

## [2.33.0] - 2026-12-31

### Added

- A download that may be for another show can be answered with "It's the right one" or "Wrong show" (in `attention`) (MickMarch/medialab#274).

## [2.32.0] - 2026-12-31

### Removed

- The question what to do with a season that is not there as one download: Auto-download goes on by itself (MickMarch/medialab#274).

## [2.31.0] - 2026-12-31

### Added

- `attention` goes through everything that needs you, one by one, with a button for everything that can be done, and Skip and Stop. A message about something that needs an admin has a "Show me" button that leads there (MickMarch/medialab#263).
- `done with dune`: an admin sees what would be deleted, anyone else can tell the admins that a title is not needed anymore (MickMarch/medialab#263).

## [2.30.0] - 2026-12-30

### Added

- Every call says who wrote or pressed, so the gateway can tell admins and general users apart; what is not allowed is answered in plain words (MickMarch/medialab#262).
- A title that is over the limit of a general user says that an admin has to agree first (MickMarch/medialab#262).

### Changed

- Until a Discord person is connected to someone in the web UI, they may do what a general user may (MickMarch/medialab#262).

## [2.29.0] - 2026-12-30

### Added

- `add dune`, `add the bear` and `add the bear season 2`: a movie that is out or one season is fetched after the button; a movie that is not out, or a show, shows its options first (MickMarch/medialab#260).
- A show can be added as a whole, some seasons of it, or only its new episodes, with a switch for whether to keep adding new ones (MickMarch/medialab#260).
- `keep me posted about dune`, `keep adding the bear`, `stop adding the bear` and `coming up` (MickMarch/medialab#260).

### Changed

- The words of the web UI: Add to Library, Choose a version, Coming Up, Just keep me posted, ready to watch. Everything that could be written before still works (MickMarch/medialab#260).
- The menu says Coming Up and Release dates; menus sent earlier keep working.
- The resolution of what is added comes from the settings unless one is chosen.
- What is being downloaded already is not offered or added again, except as another season or episode (MickMarch/medialab#260).
- Options in an older message save nothing when the title was changed or removed since (MickMarch/medialab#260).
- `add the bear season 2 in 4k` lists the versions of that season in 4K.

## [2.28.0] - 2026-12-30

### Added

- `clear chat`, also in the menu, deletes all messages of the bot in the private chat after one button press. Discord does not let it delete what the other person wrote (MickMarch/medialab#254).

## [2.27.0] - 2026-12-25

### Changed

- `upcoming` starts with what is in cinemas now, and says for each title without a date what it waits for (MickMarch/medialab#247).

## [2.26.0] - 2026-12-25

### Added

- `upcoming` lists the release dates ahead of everything followed, and what was cancelled or has ended (MickMarch/medialab#242).
- When nothing is found for a movie, it can be followed from there and is downloaded once a release appears. The download step of a show offers its new episodes (MickMarch/medialab#242).

### Changed

- Auto-download is now Follow, with two levels: Download automatically, or Updates only, which replaces Pause. The old phrases still work (MickMarch/medialab#242).
- `resume` shows the button that starts downloading again instead of doing it at once (MickMarch/medialab#242).
- **Download** is now **1-tap Download** and starts at once from a title; **Choose** is **Download...**. A movie shows only the buttons that fit its release dates (MickMarch/medialab#242).

## [2.25.0] - 2026-12-23

### Added

- Reacting with a trash can to a message of the bot deletes that message (MickMarch/medialab#234).

## [2.24.0] - 2026-12-23

### Added

- The address of the web UI can be changed from Discord, with **Change address** under `link` or by writing "change the link to 192.168.1.20". Only addresses at home are taken (MickMarch/medialab#230).

## [2.23.0] - 2026-12-23

### Added

- The bot understands plain phrases such as `download dune`, `what's downloading` and `pause the bear`, and remembers the last list and title for 30 minutes. Writing never starts, stops or deletes anything; a button does (MickMarch/medialab#210).
- **Download** gets the best version by itself, beside **Choose** (MickMarch/medialab#210).
- Any title can be added to Auto-download with its options, and one on the list can be paused, resumed, checked and changed (MickMarch/medialab#210).
- Cast, a person's movies and shows, trailers, episodes with what is missing, **Redo** for a finished download (MickMarch/medialab#210).
- **Library**: what is in Jellyfin, and deleting a movie, a season or a file (MickMarch/medialab#210).
- **Website** and `link`: the address of the web UI at home (MickMarch/medialab#210).
- A daily count in the log of commands, titles, small talk and messages not understood, without their text (MickMarch/medialab#210).

### Changed

- **Delete** works on the library instead of the job list, so it also finds files medialab did not download (MickMarch/medialab#210).

## [2.22.0] - 2026-12-23

### Added

- Only people approved in the web UI can use the bot, and only in a private message. Everyone else gets one of about 100 rude lines that give nothing away (MickMarch/medialab#213).
- A menu of buttons, opened by writing `menu`. Writing a title searches for it (MickMarch/medialab#213).

### Changed

- When the gateway does not answer, a search says so instead of "no results" (MickMarch/medialab#213).

### Removed

- Every slash command, because Discord shows them to everyone who shares a server with the bot. The menu replaces them, except `/settings` and the rarer job filters, which are in the web UI (MickMarch/medialab#213).

## [2.21.0] - 2026-12-22

### Added

- **Auto-download** for movies as well as shows, one tap with the defaults, and **Stop auto-download** (MickMarch/medialab#205).
- Downloading a movie that is in the library already asks **Keep both** or **Replace** (MickMarch/medialab#205).

### Changed

- Save and Follow are one button. `/watchlist` lists everything that downloads automatically and filters by type instead of kind (MickMarch/medialab#205).

## [2.20.0] - 2026-12-22

### Added

- `/notifications on` and `/notifications off`: a private message when new media is ready. Every message is reported to the gateway as sent, refused or to be tried again, so a disconnect or outage loses none (MickMarch/medialab#206).

## [2.19.1] - 2026-11-03

### Security

- certifi 2026.10.23 and aiohttp 3.14.5 (pip-audit).

## [2.19.0] - 2026-10-07

### Added

- The bot reports its Discord login result to the gateway
  (`POST /credentials/discord_token`): `ok` once logged in, `invalid` with the
  failure detail when the token is refused, so a dead token is announced even
  though Discord itself cannot carry the message (MickMarch/medialab#136).

### Changed

- medialab-contracts pin moved to the release carrying the credential models.

## [2.18.0] - 2026-10-05

### Added

- `/settings show`, `/settings set <service> <key> <value>` and
  `/settings reset <service> <key>`: the suite's runtime settings from Discord,
  through the gateway's `/settings` routes. Service and key are autocompleted;
  every reply states when the change applies.

## [2.17.0] - 2026-10-05

### Changed

- A download the gateway refuses with a retryable code (`SOURCE_UNREACHABLE`,
  `TMDB_UNAVAILABLE`) shows the gateway's own detail instead of the generic
  failure message, without probing `/health`. The client returns a
  `GatewayError` for a parsed error envelope; other codes keep today's
  messages.

## [2.16.0] - 2026-10-04

### Added

- `/jobs` offers a Dismiss select beside Retry for `FAILED` and `NEEDS_ATTENTION`
  jobs: one tap closes a job a human judged not worth pursuing, files untouched.

## [2.15.0] - 2026-10-03

### Added

- The startup health line reports whether the VPN is bound, with a warning
  when it is not. A failed download now says so when the gateway reports the
  VPN unbound, instead of a generic failure (MickMarch/medialab#114).

## [2.14.0] - 2026-09-27

### Added

- Title cards for shows gain **Follow** / **Unfollow**: one tap follows the
  show for new episodes only at the default resolution (saving it first when
  it is not on the watchlist yet); Unfollow keeps the show saved. Every other
  follow control is web only.
- `/watchlist` takes an optional `kind` (`Saved` or `Following`); a followed
  show's line shows `following` and its last submitted episode.

### Changed

- **Breaking:** `/wishlist` is now `/watchlist`. The title card button reads
  **Save** / **Unsave**, and list markers are `saved` / `following` instead of
  `wishlisted`.
- `medialab-contracts` pinned to v1.0.0 (watchlist and follow models replace
  the wishlist ones).

## [2.13.0] - 2026-09-27

### Changed

- Picking a torrent sends the season and episode the search was scoped with
  to `POST /download`, so the job records its scope. A movie or whole-series
  pick sends neither. `JobView` gains optional `season` and `episode`.
- `medialab-contracts` pinned to v0.11.0.

## [2.12.0] - 2026-09-27

### Added

- `/jobs`: jobs qBittorrent is fetching show a fixed-width text progress bar
  with percent and ETA (`12m`, `3h 05m`, `2d 4h`; `-` when unknown).
- `/search` and `/popular` mark titles already on the wishlist
  (`wishlisted`); `/search` options also mark titles `in Jellyfin`.

### Changed

- medialab-contracts pin bumped to v0.10.0 (`JobProgress`).

## [2.11.0] - 2026-09-27

### Added

- `/popular type:<movie|show> [genre]`: trending titles with rating and an
  "in Jellyfin" marker, genre autocomplete, and a title card with the poster,
  overview, **Download** (same scope and torrent steps as `/search`) and
  **Wishlist** / **Remove**.
- `/wishlist`: the shared wishlist, each title with **Download** and **Remove**.
- `/search` shows the chosen title's poster as a thumbnail.

### Changed

- medialab-contracts pin bumped to v0.9.0 (discover and wishlist models,
  `poster_url`).

## [2.10.0] - 2026-09-26

### Changed

- Download sends the picked torrent's name, so `/jobs` and `/delete` show it
  while the download runs.

## [2.9.0] - 2026-09-26

### Changed

- `/search` also searches torrents for what you typed plus the picked year,
  for titles TMDB spells differently from release names.

## [2.8.0] - 2026-09-26

### Changed

- `/delete` labels each download `Title (Year)` and shows status, date and the
  release name, so two copies of one title (wrong language, right language)
  can be told apart. The command and its messages spell out the three steps
  and that nothing is touched before the red Delete button.

## [2.7.0] - 2026-09-26

### Added

- `/delete`: pick a download, see exactly what will be removed (torrent,
  download folder, placed library files, Jellyfin path), confirm with a red
  button valid for a minute. Refused plans show the reason and no button.

## [2.6.1] - 2026-09-25

### Fixed

- `/transfers` and `/jobs` no longer fail silently (Discord rejects an embed
  with more than 25 fields, leaving the command "thinking"): they show the
  first 25 and a footer saying how many more exist.

## [2.6.0] - 2026-09-25

### Added

- The torrent picker shows the audio language tag parsed by the downloader
  (`· FRENCH`, `· ITALIAN/ENGLISH`, `· MULTi`); untagged releases show
  nothing extra.

## [2.5.0] - 2026-09-25

### Changed

- `/jobs` offers the retry control for `NEEDS_ATTENTION` jobs as well as
  `FAILED`; startup logs the gateway's `needs_attention` count.

## [2.4.0] - 2026-09-24

### Added

- The torrent picker shows each result's size next to its seeder count
  (`123 seeders · 8.0 GB`, decimal units).
- `/stop-seeding`: pauses every completed (seeding) torrent through the
  gateway; in-progress downloads are never touched. Ephemeral reply.

## [2.3.1] - 2026-09-21

### Fixed

- Discord login retries connection and DNS failures with capped exponential
  backoff (`LOGIN_MAX_ATTEMPTS`, `LOGIN_BACKOFF_BASE_SECONDS`,
  `LOGIN_BACKOFF_MAX_SECONDS`) instead of exiting and crash-looping the
  container. A bad token still fails immediately. Shutdown is now logged.

## [2.3.0] - 2026-09-21

### Changed

- Every gateway path is built from medialab-contracts v0.4.0 `API_PREFIX`, the
  key header from `API_KEY_HEADER`, and TMDB detail routes from
  `MediaType.value` instead of `/movie/` and `/show/` literals. Wire values
  unchanged.

### Changed

- CI calls the workspace's shared reusable workflow (`MickMarch/medialab`
  `python-ci.yml`) instead of carrying its own copy of the quality gate.
- Releases publish automatically from the CHANGELOG section matching the
  pushed tag (shared `release.yml`).
- Dependabot updates arrive grouped, one PR per ecosystem.

## [2.2.0] - 2026-07-20

### Changed

- Download submission sends `source_url` (was `magnet_uri`) to the gateway - the
  picked result's URL, now either a magnet or an http `.torrent` file URL. The
  torrent picker accepts a `.torrent` link instead of rejecting anything
  non-magnet, so results from plugins that return `.torrent` links (e.g.
  torlock) are downloadable.
- Jobs are addressed by the gateway's surrogate `job_id`, not the torrent hash:
  the retry picker keys on `job.id`, `retry_job` calls `/jobs/{id}/retry`, and
  the download-confirmation message shows the job id. `JobView.id` is now a
  string and `JobView.torrent_hash` is nullable (a `.torrent`-URL job may not
  have its hash stamped yet).

## [2.1.1] - 2026-07-17

### Fixed

- Show torrent searches no longer append the series' premiere year to the
  query. Release names do not include it, so "The Wire 2002" returned zero
  hits for every scope. Shows now search on the bare title; movies keep
  `Title YYYY`.

## [2.1.0] - 2026-07-02

### Added

- TV season/episode scope picker. After picking a show, the bot fetches the
  season list from `GET /search/tmdb/show/{id}` and presents a scope Select
  (whole series / a season / a single episode). Picking a season opens an
  episode Select (whole season / a specific episode). The chosen scope is
  threaded into `GET /search/torrents` so older seasons are no longer buried by
  the latest season's higher-seeded packs. Movies are unaffected - they skip
  straight to the torrent picker.
- `run_torrent_search` shared helper (`views/torrent.py`) driving the scoped
  search + torrent picker for both the movie path and the TV scope pickers.

### Changed

- `OrchestratorClient.search_torrents` now takes a required `media_type` and
  optional `season`/`episode`.
- `medialab-contracts` pin bumped to v0.3.0.

## [2.0.0] - 2026-06-29

Breaking: the bot is rewired onto the medialab-orchestrator gateway as its sole
dependency. The client surface, config fields, and command set changed
incompatibly with v1.0.0 (which talked directly to torrent-downloader).

### Fixed

- `/jobs` crashed with `TypeError: expected view parameter to be of type View ...
  not NoneType` when no job in the result set was failed. The cog now omits the
  `view` kwarg entirely rather than passing `view=None` (which discord.py
  rejects). Regression-guarded by a test that mirrors discord.py's contract.

### Added

- Dockerfile + `.dockerignore`: two-stage uv install with git for the
  `medialab-contracts` git-ref dependency, non-root user, no `EXPOSE`
  (outbound-only client). Enables the bot in the root `docker-compose.yml`.
- `/jobs [status]` command surfacing the orchestrator's pipeline lifecycle, with
  a retry control for failed jobs (`POST /jobs/{hash}/retry`).
- `medialab-contracts` dependency (pinned `v0.2.0`); `MediaType`, `ErrorResponse`,
  and `TransferInfo` now come from the shared package instead of local copies.
- `media.py` mapping TMDB's `movie`/`tv` media types onto the shared
  `MediaType` (`movie`/`show`).
- Ruff lint + format configuration enforcing the workspace rule set
  (`E,F,I,UP,B,SIM,PLR2004`, magic-value ban via `PLR2004`).
- Mypy static type checking with the pydantic plugin; discord.py
  interaction/view typing artifacts relaxed per-module (not behavior bugs).
- Pre-commit hooks (ruff, whitespace, eof, yaml/toml checks).
- Dependabot config for `uv` and GitHub Actions updates.
- GitHub Actions CI workflow (the first for this service): ruff lint, format
  check, mypy, tests, and a project-dependency audit.

### Changed

- **Rewired the bot onto the medialab-orchestrator gateway as its single
  dependency.** All calls now target the orchestrator; the client is renamed
  `OrchestratorClient`. Download submits `{magnet_uri, media_type, tmdb_id}` and
  receives a pipeline job; `/transfers` renders the gateway's merged
  transfers+jobs view; `/storage` no longer sends a path; startup health uses
  the orchestrator's aggregated downstream-reachability signal.
- The TMDB pick now threads `tmdb_id` + `media_type` through to the download
  call (previously only the title string flowed on), as the gateway requires
  both and does no title guessing.
- Bumped `aiohttp` (>=3.14.1) and `pydantic-settings` (>=2.14.2) to clear CVEs
  surfaced by the new dependency audit.
- Replaced a magic `200` status comparison with `httpx.codes.OK`.

### Removed

- The `/torrent` direct-search command (and its cog): it cannot supply the
  `tmdb_id` + `media_type` the gateway requires, so `/search` is the sole
  download path. The torrent resolution-picker view is retained for the
  `/search` flow.
- Bot tech-debt config (`torrent_downloader_url`/`_api_key`,
  `torrent_save_path`, `tmp_docker_save_path`), replaced by `orchestrator_url`
  and `orchestrator_api_key`. Placement and downstream fan-out live behind the
  gateway now.

## [1.0.0] - 2026-06-08

### Added

- `/torrent <query>` slash command - skips TMDB, searches torrents directly and presents resolution picker
- `/transfers` slash command - lists active downloads with progress, state, and speed
- `/storage` slash command - shows disk usage for the configured path
- `TorrentSelectMenu` and `TmdbSelectMenu` views extracted to `views/` module, wiring full search-to-download flow
- `DiskUsageResponse`, `TransferInfoResponse`, `TorrentSearchResponse`, `DownloadResponse`, `ErrorResponse`, `TmdbMediaDetailResponse` schemas
- `_BaseClient`, `_TmdbMixin`, `_TorrentsMixin`, `_StatusMixin` - client split into domain mixins for maintainability
- `AppConfig` settings: `torrent_save_path`, `tmp_docker_save_path`, `select_max_results`, `torrent_results_per_resolution`, `torrent_search_timeout_seconds`
- `TMP_DOCKER_SAVE_PATH` env var - the bot and torrent-downloader run in separate containers without a shared filesystem, so `/storage` queries the docker-visible mount path rather than the host path
- 81 unit tests covering client, schemas, embeds, views, and cogs

### Changed

- Collapsed nested `StorageResponse`/`DiskUsage` into flat `DiskUsageResponse` matching the actual API shape
- `TorrentResult` fields renamed to snake_case (`file_name`, `seeders`, etc.) with Pydantic aliases for the camelCase API response; `seeders`/`leechers` constrained to non-negative
- `_parse` made generic so client methods return correctly-typed models
- All slash command responses now ephemeral; `/search` and `/torrent` show a progress message that is edited in place as results arrive

### Fixed

- Interaction flow hardened against expired tokens and double-acknowledgement during multi-step select flows
- Torrent search timeout configurable and enforced via `_torrent_search_timeout`

## [0.1.0] - 2026-06-04

### Added

- `/search <query>` slash command - searches TMDB, returns embed with results and a select menu
- `TorrentDownloaderClient` - httpx wrapper with constructor-injected URL and API key
- `AppConfig` via `pydantic-settings`, loaded from `.env`
- Startup health check against torrent-downloader; warns if unreachable or VPN not bound
- Guild-scoped slash command sync on bot ready via `setup_hook`
- `HealthResponse`, `TmdbSearchResult`, `TmdbSearchResponse` Pydantic schemas
- 25 unit tests covering client, schemas, embeds, and cog behavior

### Fixed

- Hardened client against `JSONDecodeError` and `ValidationError` on malformed API responses
- `/search` defers interaction before API call to avoid Discord 3-second timeout
- Select menu callback guards against malformed `interaction.data`

[Unreleased]: https://github.com/MickMarch/medialab-bot/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/MickMarch/medialab-bot/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/MickMarch/medialab-bot/releases/tag/v0.1.0
