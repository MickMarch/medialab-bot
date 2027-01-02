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

Only people approved in the web UI, under Settings > People. A person
writes anything to the bot in a private message, appears there, and is let in
with **Approve**; the bot then says hello. The first person is approved the same
way. **Remove** takes effect at their next message or button press.

Every call to the gateway carries who it is for, and the gateway decides. Someone
who is connected to a person in the web UI (People) may do in Discord what that
person may do there; anyone else who is approved is a general user, who looks
around, adds titles and takes off what they added themselves. What only an admin
may do is answered with a line that says so.

Everyone else, and everyone inside a server, gets one of about 100 rude lines
that say nothing about what the bot does, at most one per person every 10
seconds. The bot registers no commands, because Discord shows a bot's commands to
everyone who shares a server with it.

When the gateway does not answer, the last list it gave counts.

## What you can write

Fixed phrases, no AI. Capitals, punctuation, "please" and small typing mistakes in
the command words do not matter; a title goes to TMDB as it is written.

| About | For example |
|---|---|
| A title or person | `dune`, `find dune 2021`, `movies with zendaya`, `who is in dune`, `trailer for dune` |
| Adding | `add dune`, `add the bear`, `add the bear season 2`, `download dune`, `the bear s02e05`, `dune in 4k`, `show me versions of dune` |
| Popular | `what's popular`, `popular horror movies`, `new shows` |
| Coming Up | `coming up`, `upcoming`, `keep adding the bear`, `add the bear from season 3`, `keep me posted about dune`, `check the bear now`, `stop adding the bear` (the older `follow dune`, `updates only for the bear`, `stop following the bear`, `add dune to auto download`, `pause the bear`, `resume` and `my watchlist` work too) |
| Episodes | `episodes of the bear`, `what am I missing from the bear` |
| Jobs | `what's downloading`, `is dune done`, `what failed`, `retry dune`, `dismiss dune`, `redo dune` |
| Attention | `attention`, `what needs attention`: what needs you, one after the other, with a button for everything that can be done. Episodes of a show that are stuck for the same reason come together, with one answer for all. An admin can have it search again with lower quality or fewer sharers (**Other options**), and sees what was found before anything starts |
| Library | `do I have dune`, `what movies do I have`, `delete dune`, `delete the bear season 1`, `done with dune` |
| The rest | `how much space is left`, `stop seeding`, `messages on`, `clear chat`, `link`, `menu`, `help`, `cancel` |

- **Writing never starts, stops or deletes anything.** The bot shows what it
  understood with a button to do it. Only what is easy to undo happens at once:
  changing an added title to news only, check now,
  messages on or off. A name that only resembles one on
  the list is asked about first.
- **It remembers** the last list and title of each person for 30 minutes, so `the
  first one`, `season 2` and `download it` work. A restart forgets them.
- **A title that reads like a command** ("Get Out") is found when TMDB knows it by
  exactly that name. Otherwise the answer has a **Search instead** button, and text
  in quotes or after `search` is always a title.
- **What it misses:** once a day the log counts commands, titles, small talk and
  messages not understood. The bot never logs what was written; the gateway
  logs its requests, search text included, like those of the web UI.

## A title's buttons

**Add to Library** fetches the best version of a movie at once when it is out at home,
and otherwise waits for it. For a show it asks what to add: the whole show, some
seasons, only new episodes or everything from one episode on, and whether to keep
adding new episodes. **Choose a version** opens the list, unless the movie is not out
anywhere; **Showtimes** (a web search) is there while it is in cinemas. **Just keep me
posted** sends news about the dates and adds nothing. An added title has **Options**
instead. When nothing is found for a movie, it can be added for later from there.

## Removing a message

React with the trash can (`:wastebasket:`) to a message of the bot in a private
message, and the bot deletes it, however old it is. Only the message goes: a download
that was started goes on. A reaction made while the bot is off is missed; take it off
and add it again.

`clear chat`, or **Clear chat** in the menu, deletes all of them after one button
press. Discord lets a bot delete only its own messages in a private chat, one at a
time, so what you wrote stays and a long history takes a while. What the bot sends
after the press stays too.

## The menu

Popular, Release dates, Coming Up, Library, Downloads, Jobs, Needs attention, Storage,
Stop seeding, Delete, Messages on/off, Website and Clear chat. The menu works for good, also after a restart. Other
buttons stop working after an hour or a restart; write again or open the menu.

**Website** (or `link`) answers with the gateway's setting `web_address`. **Change
address** below it opens a form, and `change the link to 192.168.1.20` asks before
it saves. Both take only an address at home (a private network, or a name like
`gamingpc.local`), so nobody can lead the others to a page elsewhere. It is the
one setting the bot can change.

Tidy names, Clean up, the other settings and approving people are in the web UI only.

## Gateway routes

| For | Routes |
|---|---|
| Titles and people | `GET /search/tmdb`, `GET /search/tmdb/{movie\|show}/{id}/videos`, `GET /titles/{movie\|show}/{id}`, `GET /search/people`, `GET /people/{id}`, `GET /discover/{movie\|show}`, `GET /discover/{movie\|show}/genres` |
| Adding | `POST /download/best`, `GET /search/torrents`, `POST /download` |
| Shows | `GET /shows/{id}`, `GET /watchlist/show/{id}/episodes` |
| Coming Up | `GET /watchlist`, `GET /watchlist/upcoming`, `GET /watchlist/movie/{id}/release`, `PUT` and `DELETE /watchlist/{movie\|show}/{id}`, `PUT /watchlist/{movie\|show}/{id}/follow`, `POST .../follow/pause`, `resume` and `check`, `POST /watchlist/movie/{id}/retry`, `DELETE /watchlist/show/{id}/episodes/{season}/{episode}/submission`, `POST /watchlist/show/{id}/seasons/{season}/decision` |
| Jobs | `GET /jobs`, `POST /jobs/{id}/retry`, `dismiss` and `redo`, `GET /transfers`, `POST /transfers/stop-seeding` |
| Attention | `GET /attention`, `POST /attention/{id}/{action}`, `POST /titles/{movie\|show}/{id}/attention/{action}`, `POST` and `DELETE /titles/{movie\|show}/{id}/search`, `POST /titles/{movie\|show}/{id}/search/accept`, `POST /library/{item}/done-with` |
| Library | `GET /library`, `GET /library/{item}/files`, `POST /library/deletion-plan`, `POST /library/delete`, `GET /storage` |
| Messages and people | `PUT` and `DELETE /notices/recipients/{id}`, `PUT /bot/people/{id}` |
| Website | `GET /settings`, `PUT /settings/medialab-orchestrator/web_address` |

All routes are under `/api/v1` on the orchestrator. A `429` (rate limit) is answered
with "try again in a moment". Startup logs the gateway's
aggregated health (`GET /health`). After login the bot reports its Discord token
state to the gateway (`POST /credentials/discord_token`), the one credential the
workers cannot check; a refused token is reported as `invalid` before the process
exits.

Deferred: raw torrent search without TMDB (tracked as
[MickMarch/medialab#26](https://github.com/MickMarch/medialab/issues/26)).

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy src
```

Standards, workflow and release process: [workspace CLAUDE.md](../CLAUDE.md).
Code-local notes: [CLAUDE.md](CLAUDE.md).
