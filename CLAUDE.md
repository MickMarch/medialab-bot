# CLAUDE.md - medialab-bot

Workspace rules, conventions, standards and workflow live in the root
[`medialab/CLAUDE.md`](../CLAUDE.md); it is the authority when anything here
disagrees. This file holds only what is specific to this code.

## Commands

```bash
uv sync --dev
uv run medialab-bot
uv run pytest
uv run pytest tests/chat -k watchlist
```

## Config

`.env.example` is the authoritative variable list; `config.py` holds the
defaults. The bot has exactly one downstream: `ORCHESTRATOR_URL` +
`ORCHESTRATOR_API_KEY`. No placement or save-path config belongs here.

## Architecture

Thin UI layer over the medialab-orchestrator gateway. No business logic, no
server-side session: multi-step state lives in Discord message components and 30 minutes of memory.
What people can write and press, and the gateway routes used: [README](README.md).

**Access:** no commands are registered, ever: Discord lists them to everyone who
shares a server with the bot. Every message passes `Door` through `Conversation`,
and every button press through `PrivateView.interaction_check`, so every view
must extend `PrivateView` (a test enforces it). A brush-off must not hint at what
the bot is for, that some people have access, or that anyone runs it.

**A message, step by step:** `Conversation` asks the `Door`, `phrases.understand`
turns the text into a `Request` (pure, no I/O), `Commands.run` calls one action
with a `Reply`. A `Reply` is where answers go: the same action answers a message,
a menu button and a pick from a list.

**Writing is safe, always:** text may only look, or do what is easy to undo;
it never lets a title be downloaded that had updates only.
Anything else shows a button. When an open list is answered by text ("the second
one"), an `Option` with `by_text` asks first. `tests/chat/test_safety.py` writes
every phrase and fails when one reaches a changing gateway call; a new gateway call
has to be added to one of its two lists.

**Who is asking:** making a `Reply` sets the person for every gateway call of that
task (`client/_asking.py`), so an action never passes it on. What the bot needs
itself, such as the web address, runs inside `for_the_bot`. A refusal of the person
is raised as `RefusedError` and told by `Conversation` or the view; an action
catches it only when it has something better to show.

**Memory:** `Memory` keeps the last list and title of each person for 30 minutes.
It is the only state between messages, and losing it must cost nothing.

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
├── conversation.py what to do with a message: brush-off, title or command
├── phrases.py     the phrase table and understand(text) -> Request; pure
├── commands.py    Request -> action; help and "did not get that"
├── memory.py      per person, the last list and title for 30 minutes
├── matching.py    finds the title a text means in a list; pure
├── releases.py    which buttons a movie gets by its release dates, and how dates read
├── titles.py      Title: one shape for a title from TMDB, watchlist, job or library
├── home_address.py whether an address is one at home; the bot hands out no other
├── small_talk.py  the talk lines, no repeats
├── tally.py       messages per kind and day, for the log; never their text
├── config.py      AppConfig (pydantic-settings)
├── constants.py   Discord limits and other named values
├── format.py      presentation helpers (sizes, ETA, progress bar)
├── startup.py     bounded retry with backoff around the Discord login
├── delivery.py    sends one private message and classifies the result: sent, refused, try again
├── media.py       TMDB media type -> contracts MediaType
├── client/        OrchestratorClient as mixins: _asking (who a call is for), _base (verbs and parsing; `*_or_error` returns
│                  the gateway's refusal), _tmdb, _titles (detail, videos, people), _discover,
│                  _torrents (search, download, best, redo), _watchlist (follow, episodes,
│                  seasons), _library, _jobs, _attention, _status, _settings, _people, _notices
├── schemas/       tmdb, torrents, transfers, jobs, system, downloads, actions, watchlist, errors
├── actions/       part (the base: client, config, NO_ANSWER_MESSAGE), titles (search and card),
│                  people, downloads (best, versions, submit), discover, watchlist, episodes,
│                  jobs, attention (what needs somebody, one by one or a whole group), library, status (downloads, storage, seeding, messages, website),
│                  chat (clear the private chat);
│                  `Actions` holds them all
├── cogs/          notifications (the loop that delivers waiting messages and refreshes the list)
├── views/         base (PrivateView, Reply, Option, ActButton, PickView), menu,
│                  follow (the form of adding a title), form (one line to fill in, in a window)
└── embeds.py      embed builders

tests/
├── chat/          gateway (a stand-in with a small library), person (writes, presses, picks and
│                  checks Discord's limits), test_conversations, test_safety
├── test_phrases.py what each message must mean, and titles that contain command words
└── ...            one file per module; cogs/ for the delivery loop
```

## Testing patterns

- Test an action through the `mick` fixture: write, press, pick, then look at what is
  shown and which gateway call was made. Never mock `httpx` outside `test_client.py`.
- The torrent search pattern is `Title YYYY`, never `Title (YYYY)`;
  parentheses appear only in display strings. Keep that when touching
  `actions/downloads.py`.
