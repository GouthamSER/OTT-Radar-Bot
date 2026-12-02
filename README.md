# 📡 OTT Radar Bot

Telegram bot. Check if movie is on OTT (India), release date, genres.

- PM: type movie name. `/start` or `/genre` -> genre buttons.
- Group: `/ott moviename`. Reply + command delete after 60s. Bot needs admin with "Delete messages".

## Env vars
API_ID, API_HASH, BOT_TOKEN, TMDB_KEY (see .env.example)

Get TMDB key: https://www.themoviedb.org/settings/api

## Healthcheck
HTTP server on $PORT (default 8000). `GET /` and `GET /health` return `OK`.

## Run local
    pip install -r requirements.txt
    export $(cat .env | xargs)
    python bot.py

## Koyeb
1. Push repo to GitHub.
2. Create Service -> GitHub -> pick repo -> Builder: Dockerfile.
3. Env vars: API_ID, API_HASH, BOT_TOKEN, TMDB_KEY.
4. Exposed port: 8000, HTTP. Health check: HTTP, path `/health`, port 8000.

## Render
1. Push repo to GitHub.
2. New -> Blueprint -> pick repo (uses render.yaml), or New Web Service -> Docker.
3. Health check path `/health`. Set 4 env vars.
4. Free plan sleeps without traffic. Ping `/health` with UptimeRobot every 5 min.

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
