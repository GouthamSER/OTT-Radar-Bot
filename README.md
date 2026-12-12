# 📡 OTT Radar Bot

Telegram bot. Check if a **movie or series** is on OTT in India, release dates, genres, trailer.

## Features
- 🎬📺 Movies and TV series.
- 🔍 Smart search: exact match first, pick list when many ("Jailer" -> 3 options), spell check ("Did you mean").
- 📅 `/upcoming`: OTT releases this week (movies + series premieres).
- 🎭 Genre browser.
- 🌴 Malayalam mode (`/lang`): bot text, titles, genres and synopsis in Malayalam. Malayalam films listed first in `/upcoming` and genres. Search works with Malayalam script too.
- 🔔 OTT notify (admin only, PM): bot PMs you when a title gets an OTT date, date changes, or goes live. Released title = one last alert, then auto removed from watchlist.
- 🍃 MongoDB storage (optional).
- 🌴🪔 Malayalam and Tamil "this week" lists.
- ⚙️ Per-group settings, inline mode, admin error alerts, self-ping, feed catch-up.
- 📢 Daily channel feed: new OTT releases posted every morning.
- ❤️ Healthcheck endpoint for Koyeb / Render / Heroku.

## Commands
| Where | Command | What |
|---|---|---|
| PM | type a name | check movie / series (spell check, pick list) |
| PM | `/start`, `/genre` | menu with buttons |
| PM | `/lang` | choose English or മലയാളം (saved per user) |
| PM + group | `/upcoming` | OTT releases this week |
| PM + group | `/malayalam`, `/tamil` | this week's OTT releases in that language (also buttons in PM menu) |
| PM | `/notify name` | admin only: watch a title, PM alert on OTT date / live |
| PM | `/watchlist` | admin only: see and remove watched titles |
| PM | `/feednow` | admin only: post daily feed now (test) |
| Group | `/ott name` | check a title (reply + command auto delete) |
| Group | `/genre action` | OTT releases by genre |
| Group | `/settings` | group admins only: language, auto-delete time, bot on/off for that group |
| Anywhere | `@yourbot name` | inline mode: pick a result, card is posted in that chat |

Group needs bot admin with "Delete messages". Group has no buttons by design (except `/settings` panel).

### Inline mode setup
BotFather -> `/setinline` -> choose the bot -> set placeholder text, e.g. `Movie or series name`.
Then type `@yourbot jailer` in any chat.

### Group settings
`/settings` in a group (group admins and bot admins only) shows 3 buttons:
- 🌐 Language: English or മലയാളം for that group
- 🗑 Delete: 30s, 60s, 120s, off
- 📡 Bot: ON or OFF (OFF = bot ignores commands in that group)

Saved in MongoDB (or `groups.json`). `GROUP_LANG` only sets the default for groups that never opened `/settings`.

## Reliability
- **Self-ping**: free Koyeb / Render sleep without traffic. Bot pings its own `/health` every `PING_MINUTES` (default 10). Public URL is auto-detected from `KOYEB_PUBLIC_DOMAIN` / `RENDER_EXTERNAL_URL`, or set `SELF_URL`.
- **Feed catch-up**: last feed date is saved. If the bot was down at `FEED_HOUR`, it posts the missed feed on next start (same day, after `FEED_HOUR`). Needs one successful feed first, and MongoDB to survive redeploys.
- **Admin alerts**: bot PMs every `OWNER_ID` admin when TMDB key is rejected, TMDB rate limit hits, MongoDB fails, or the feed / watchlist check crashes. Same problem alerts once per hour. Admin must press /start in bot PM once.

## Env vars
Required: `API_ID`, `API_HASH`, `BOT_TOKEN`, `TMDB_KEY` (see `.env.example`)

Admin / notify:
- `OWNER_ID`: your Telegram user id. Several admins: `111,222`. Admin must press /start in bot PM once, else bot cannot PM.
- `CHECK_HOURS`: how often watchlist is checked, default `6`.
- `WATCH_FILE`: watchlist storage, default `watchlist.json`.

Language:
- `GROUP_LANG`: `en` (default) or `ml`. Language for groups and channel feed. PM users choose their own with `/lang`.
- `PREFS_FILE`: where user language is saved, default `prefs.json` (same disk note as watchlist).

Keep-alive:
- `SELF_URL`: public URL for self-ping (auto-detected on Render and Koyeb). `PING_MINUTES`: default `10`.

Optional (daily feed):
- `FEED_CHANNEL`: channel id (`-100...`) or `@username`. Bot must be channel admin with post rights.
- `FEED_HOUR`: hour in IST, default `9`.

Get TMDB key: https://www.themoviedb.org/settings/api

## Storage (MongoDB)
Set `MONGO_URI` and the bot keeps watchlist + user language in MongoDB. Survives redeploy and restart.
No `MONGO_URI` -> JSON files (`watchlist.json`, `prefs.json`), wiped on free hosts at redeploy.
If MongoDB is down at start or during run, bot falls back to files and keeps working.

Setup (Atlas free tier):
1. https://cloud.mongodb.com -> create free M0 cluster.
2. Database Access -> add user + password.
3. Network Access -> allow `0.0.0.0/0` (hosts have changing IPs).
4. Connect -> Drivers -> copy URI (`mongodb+srv://user:pass@cluster.../`). Set as `MONGO_URI`.
5. Optional `MONGO_DB` (default `ottradar`). Collections `watch` and `prefs` are created automatically.

Auto cleanup: once a watched title is released on OTT (streaming now, or release date reached), the admin gets one alert and the entry is deleted. Watchlist only holds titles still waiting.

## Resource use
About 70 MB RAM idle, near-zero CPU. Fits free 512 MB plans. TMDB responses cached 10 min (max 500 entries).

## Healthcheck
HTTP server on `$PORT` (default 8000). `GET /` and `GET /health` return `OK`.

## Run local
    pip install -r requirements.txt
    export $(cat .env | xargs)
    python bot.py

## Koyeb
1. Push repo to GitHub.
2. Create Service -> GitHub -> pick repo -> Builder: Dockerfile.
3. Set env vars.
4. Exposed port: 8000, HTTP. Health check: HTTP, path `/health`, port 8000.

## Render
1. Push repo to GitHub.
2. New -> Blueprint -> pick repo (uses render.yaml), or New Web Service -> Docker.
3. Health check path `/health`. Set env vars.
4. Free plan sleeps without traffic. Ping `/health` with UptimeRobot every 5 min (also keeps daily feed alive).

## Heroku
    heroku create
    heroku stack:set container
    heroku config:set API_ID=... API_HASH=... BOT_TOKEN=... TMDB_KEY=...
    git push heroku main

Uses `heroku.yml` + Dockerfile. Web dyno binds $PORT automatically.

## Credits
- 💡 Idea & development: **Goutham Josh** ([@GouthamSER](https://github.com/GouthamSER))
- 🤝 Helper: **Claude** (Anthropic)
- 🎞️ Movie data: [TMDB](https://www.themoviedb.org) (OTT availability via JustWatch). This product uses the TMDB API but is not endorsed or certified by TMDB.

## License
MIT
