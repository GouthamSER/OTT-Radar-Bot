# 📡 OTT Radar Bot

Telegram bot to check where any **movie or series** is streaming on OTT in India — release dates, platforms, trending, theatres, genres, trailers, cast, IMDb & alerts.

## Features
- 🎬📺 **Movies & TV series** with richer cards: original language, India certification (`U`/`UA`/`A`), top cast, tagline, trailer, where-to-watch link, **IMDb button**, and **Similar** titles.
- 🔍 **Smart search**: exact match first, pick list for multiple matches, spell-check ("Did you mean") preserving year filter (e.g. `jaler 2023`).
- 📅 **OTT Releases (`/upcoming`)**: **Today / This week / This month** tabs (movies + series premieres).
- 🔥 **Trending in India (`/trending`)**: toggle **Today / This week** and **All / Movies / Series**.
- 🎟 **Theatres (`/theatres`)**: toggle **In Theatres / Coming Soon** in India.
- 📺 **Browse by OTT Platform (`/platform`)**: Netflix, Prime Video, JioHotstar, SonyLIV, ZEE5, ManoramaMAX, Sun NXT, Aha, JioCinema, Lionsgate Play, Apple TV+, MUBI (IDs fetched dynamically from TMDB India).
- 🎭 **Genre browser (`/genre`)**: supports **Movies and TV series**, filtered to India digital releases for movies.
- 🌴 **Regional "this week"**: Malayalam (`/malayalam`), Tamil (`/tamil`), Hindi (`/hindi`), Telugu (`/telugu`), Kannada (`/kannada`).
- 🌐 **Full Malayalam mode (`/lang`)**: bot text, alerts, titles, genres, and synopsis in Malayalam (with English fallback).
- 🔔 **Watchlist & OTT alerts (`/notify`, `/watchlist`)**: available to all users by default (`PUBLIC_WATCHLIST=true`, capped by `MAX_WATCH_PER_USER=10`), or admin-only (`PUBLIC_WATCHLIST=false`). Alerts on OTT date announcement/change, rent/buy availability, release day (keeps watching until the streaming platform goes live!), TV next episode, and final streaming-live alert.
- 📢 **Daily channel feed**: includes OTT platform names in the summary message, duplicate-post guard (`/feednow force` to re-post), `FloodWait` handling, and catch-up after downtime.
- 📊 **Admin tools**: `/stats` (users, groups, watches, storage, TMDB cache stats, uptime, last feed) and `/broadcast`.
- ⚙️ **Per-group settings (`/settings`)**: language, auto-delete timer, bot on/off.
- 📺 **Platform before release**: if TMDB has the platform in the India digital-release note, cards and `/upcoming` lists show it days before streaming. Otherwise a *Likely* hint from other regions (marked not confirmed).
- 🎲 **Random pick (`/random`)**: one popular title streaming in India, with filters: platform, genre, language, `series` (e.g. `/random thriller malayalam netflix`). PM card has a **Another one** button.
- 🎭 **Actor / director (`/actor name`)**: upcoming and latest films & series, tap a title for its OTT card.
- 🛡 **Flood control + bans**: per-user rate limit (`RATE_LIMIT` per `RATE_WINDOW` sec) for messages, buttons and inline; admins use `/ban`, `/unban`, `/banlist` (saved in MongoDB / meta file).
- 🍃 **MongoDB storage (optional)** with atomic JSON file fallback.
- ❤️ **Healthcheck** (`/` and `/health`) + self-ping keep-alive for Koyeb / Render / Heroku.
- 🧩 **Modular structure**: `bot.py` entrypoint + `ottradar/` package.

## Project Layout
```
bot.py                  # Entrypoint, Pyrogram client, healthcheck & background loops
ottradar/
  config.py             # Env vars, constants, platforms & regional maps
  texts.py              # English & Malayalam localization + formatting helpers
  storage.py            # MongoDB + JSON fallback (watch, prefs, meta, groups, users)
  tmdb.py               # TMDB client, TTL cache, search, discover, trending, theatres, platforms
  cards.py              # Safe HTML truncation, card builder & list formatters
  watch.py              # Public/admin watchlist & OTT state detection
  guard.py              # Rate limit (flood control) & ban list
  loops.py              # Daily feed, watchlist checker & self-ping loops
  handlers.py           # All PM, group, callback & inline handlers
```

## Commands
| Where | Command | What |
|---|---|---|
| PM | type a name | check movie / series (spell check, pick list) |
| PM | `/start`, `/genre`, `/help` | menu with buttons |
| PM | `/lang` | choose English or മലയാളം (saved per user) |
| PM + group | `/upcoming` | OTT releases (PM has Today / Week / Month tabs) |
| PM + group | `/trending` | trending movies & series in India |
| PM + group | `/theatres` | in theatres & coming soon in India |
| PM + group | `/platform name` | browse by OTT platform (e.g. `/platform netflix`) |
| PM + group | `/random [platform] [genre] [language] [series]` | random pick streaming in India |
| PM + group | `/actor name` | actor or director: upcoming + latest titles |
| PM + group | `/malayalam`, `/tamil`, `/hindi`, `/telugu`, `/kannada` | this week's OTT releases by language |
| PM | `/notify name` | watch a title for OTT alerts |
| PM | `/watchlist` | view & remove watched titles |
| Group | `/ott name` | check a title (reply + command auto delete) |
| Group | `/genre action` | OTT releases by genre |
| Group | `/settings` | group admins: language, auto-delete time, bot on/off |
| PM (admin) | `/feednow [force]` | post daily feed now (`force` bypasses same-day check) |
| PM (admin) | `/stats` | bot stats & cache health |
| PM (admin) | `/broadcast [text]` | send a message (or reply to one) to all tracked users |
| PM (admin) | `/ban id`, `/unban id`, `/banlist` | block / unblock a user, list blocked users |
| Anywhere | `@yourbot name` | inline mode |

## Env Vars
See [`.env.example`](.env.example) for the complete list.

Required: `API_ID`, `API_HASH`, `BOT_TOKEN`, `TMDB_KEY`.

Optional:
- `OWNER_ID`: Telegram user id(s), comma separated.
- `PUBLIC_WATCHLIST`: `true` (default) or `false` (admin-only).
- `MAX_WATCH_PER_USER`: default `10` (applies to non-admin users).
- `SET_COMMANDS`: `true` (default) — auto-registers all commands in Telegram's menu on startup (English + Malayalam, scoped for private/groups/admins) so you don't need `@BotFather` `/setcommands`.
- `RATE_LIMIT` / `RATE_WINDOW`: max requests per user per window (default `8` per `20` sec, `0` = off). Button taps get 2x, inline 3x. Admins are exempt.
- `CHECK_HOURS`: watchlist check interval in hours (default `6`).
- `GROUP_LANG`: `en` (default) or `ml` (default for groups & daily feed).
- `FEED_CHANNEL`: channel id (`-100...`) or `@username`.
- `FEED_HOUR`: daily feed hour in IST (default `9`).
- `MONGO_URI` / `MONGO_DB`: MongoDB Atlas persistence (default DB `ottradar`).
- `SELF_URL` / `PING_MINUTES`: keep-alive self-ping (auto-detected on Render/Koyeb, default `10` min).

## Run Local
```bash
pip install -r requirements.txt
cp .env.example .env   # fill in your values
python bot.py
```

## Deploy (Koyeb / Render / Heroku)
All use the existing `Dockerfile` (`CMD ["python", "bot.py"]`) and expose `/health` on `$PORT` (default `8000`).
- **Koyeb**: Builder `Dockerfile`, port `8000`, health check `/health`.
- **Render**: Blueprint (`render.yaml`) or Docker web service, health check `/health`.
- **Heroku**: `heroku stack:set container`, uses `heroku.yml`.

## Credits
- 💡 Idea & development: **Goutham Josh** ([@GouthamSER](https://github.com/GouthamSER))
- 🛠 Modular refactor & extra features: **Antigravity AI** · more features & testing help: **Claude** (Anthropic)
- 🎞️ Movie data: [TMDB](https://www.themoviedb.org) (OTT availability via JustWatch). This product uses the TMDB API but is not endorsed or certified by TMDB.

## License
MIT
