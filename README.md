# 📡 OTT Radar Bot

Telegram bot. Check if a **movie or series** is on OTT in India, release dates, genres, trailer.

## Features
- 🎬📺 Movies and TV series.
- 🔍 Smart search: exact match first, pick list when many ("Jailer" -> 3 options), spell check ("Did you mean").
- 📅 `/upcoming`: OTT releases this week (movies + series premieres).
- 🎭 Genre browser.
- 🌴 Malayalam mode (`/lang`): bot text, titles, genres and synopsis in Malayalam. Malayalam films listed first in `/upcoming` and genres. Search works with Malayalam script too.
- 🔔 OTT notify (admin only, PM): bot PMs you when a title gets an OTT date, date changes, or goes live.
- 📢 Daily channel feed: new OTT releases posted every morning.
- ❤️ Healthcheck endpoint for Koyeb / Render / Heroku.

## Commands
| Where | Command | What |
|---|---|---|
| PM | type a name | check movie / series |
| PM | `/start`, `/genre` | menu with buttons |
| PM | `/lang` | choose English or മലയാളം (saved per user) |
| PM | `/upcoming` | this week on OTT |
| PM | `/notify name` | admin only: watch a title, PM alert on OTT date / live |
| PM | `/watchlist` | admin only: see and remove watched titles |
| PM | `/feednow` | admin only: post daily feed now (test) |
| Group | `/ott name` | check (reply + command delete after 60s) |
| Group | `/upcoming`, `/genre action` | text list (auto delete) |

Group: bot needs admin with "Delete messages". Group has no buttons by design.

## Env vars
Required: `API_ID`, `API_HASH`, `BOT_TOKEN`, `TMDB_KEY` (see `.env.example`)

Admin / notify:
- `OWNER_ID`: your Telegram user id. Several admins: `111,222`. Admin must press /start in bot PM once, else bot cannot PM.
- `CHECK_HOURS`: how often watchlist is checked, default `6`.
- `WATCH_FILE`: watchlist storage, default `watchlist.json`.

Language:
- `GROUP_LANG`: `en` (default) or `ml`. Language for groups and channel feed. PM users choose their own with `/lang`.
- `PREFS_FILE`: where user language is saved, default `prefs.json` (same disk note as watchlist).

Optional (daily feed):
- `FEED_CHANNEL`: channel id (`-100...`) or `@username`. Bot must be channel admin with post rights.
- `FEED_HOUR`: hour in IST, default `9`.

Get TMDB key: https://www.themoviedb.org/settings/api

## Notify storage
Watchlist saved to `WATCH_FILE`. Free hosts wipe disk on redeploy/restart, so list resets. For keeping it: attach a volume and set `WATCH_FILE=/data/watchlist.json` (Koyeb volume / Render disk / Heroku has none).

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
