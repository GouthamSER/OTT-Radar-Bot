"""
OTT Radar Bot - Telegram movie OTT checker (India)
Idea & Dev: Goutham Josh (GouthamSER)
Helper: Claude (Anthropic)
"""
import os
import asyncio
import datetime
import httpx
# py3.12+/3.14: pyrogram needs a loop BEFORE import
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.enums import ChatType
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
PORT = int(os.environ.get("PORT", 8000))
TMDB = os.environ["TMDB_KEY"]
DELETE_AFTER = 60  # seconds, group only

app = Client(
    "ottbot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True
)

GENRES = {}  # id -> name


# ---------- helpers ----------
async def tmdb(path, **params):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(
            f"https://api.themoviedb.org/3{path}",
            params={"api_key": TMDB, **params},
        )
        return r.json()


async def ensure_genres():
    if not GENRES:
        g = await tmdb("/genre/movie/list")
        for x in g.get("genres", []):
            GENRES[x["id"]] = x["name"]


async def search_id(name):
    s = await tmdb("/search/movie", query=name)
    res = s.get("results")
    return res[0]["id"] if res else None


async def check_id(mid):
    d = await tmdb(f"/movie/{mid}")
    title = d.get("title", "Unknown")
    genres = ", ".join(g["name"] for g in d.get("genres", [])) or "N/A"
    head = f"🎬 {title}\n🎭 {genres}\n"

    wp = (await tmdb(f"/movie/{mid}/watch/providers")).get("results", {}).get("IN", {})
    flat = [p["provider_name"] for p in wp.get("flatrate", [])]
    if flat:
        return head + f"✅ Streaming on: {', '.join(flat)}"

    rd = await tmdb(f"/movie/{mid}/release_dates")
    today = datetime.date.today().isoformat()
    for c in rd.get("results", []):
        if c["iso_3166_1"] == "IN":
            for r in c["release_dates"]:
                dt = r["release_date"][:10]
                if r["type"] == 4 and dt >= today:
                    return head + f"⏳ OTT release: {dt}"
            if any(r["type"] == 3 for r in c["release_dates"]):
                return head + "🎥 Still in theatre. No OTT date yet."
    return head + "❌ No OTT info yet."


async def discover(gid):
    today = datetime.date.today()
    res = await tmdb(
        "/discover/movie",
        region="IN",
        with_genres=gid,
        with_release_type=4,
        sort_by="popularity.desc",
        **{
            "release_date.gte": (today - datetime.timedelta(days=30)).isoformat(),
            "release_date.lte": (today + datetime.timedelta(days=30)).isoformat(),
        },
    )
    return res.get("results", [])[:10]


async def auto_delete(*msgs):
    await asyncio.sleep(DELETE_AFTER)
    for m in msgs:
        try:
            await m.delete()
        except Exception:
            pass


def is_group(msg):
    return msg.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP)


async def genre_keyboard():
    await ensure_genres()
    btns = [
        InlineKeyboardButton(name, callback_data=f"g:{gid}")
        for gid, name in GENRES.items()
    ]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    return InlineKeyboardMarkup(rows)


# ---------- PM ----------
@app.on_message(filters.private & filters.command(["start", "genre"]))
async def pm_menu(_, msg):
    await msg.reply_text(
        "🎬 Send movie name to check OTT.\nOr pick genre 👇",
        reply_markup=await genre_keyboard(),
    )


@app.on_message(filters.private & filters.text & ~filters.command(["start", "genre"]))
async def pm_name(_, msg):
    mid = await search_id(msg.text.strip())
    if not mid:
        return await msg.reply_text("Movie not found.")
    await msg.reply_text(await check_id(mid))


@app.on_callback_query()
async def cb(_, q):
    # buttons only work in PM
    if q.message.chat.type != ChatType.PRIVATE:
        return await q.answer()
    data = q.data

    if data == "back":
        await q.message.edit_text(
            "🎬 Send movie name to check OTT.\nOr pick genre 👇",
            reply_markup=await genre_keyboard(),
        )

    elif data.startswith("g:"):
        gid = int(data[2:])
        movies = await discover(gid)
        rows = [
            [
                InlineKeyboardButton(
                    f"{m['title']} ({m.get('release_date', '?')[:4]})",
                    callback_data=f"m:{m['id']}",
                )
            ]
            for m in movies
        ]
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data="back")])
        await q.message.edit_text(
            f"🎭 {GENRES.get(gid, '')} — OTT around now:"
            + ("" if movies else "\nNone found."),
            reply_markup=InlineKeyboardMarkup(rows),
        )

    elif data.startswith("m:"):
        mid = int(data[2:])
        await q.message.edit_text(
            await check_id(mid),
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Back", callback_data="back")]]
            ),
        )

    await q.answer()


# ---------- GROUP ----------
@app.on_message(filters.group & filters.command("ott"))
async def grp_ott(_, msg):
    name = " ".join(msg.command[1:]).strip()
    if not name:
        reply = await msg.reply_text("Use: /ott moviename")
    else:
        mid = await search_id(name)
        reply = await msg.reply_text(await check_id(mid) if mid else "Movie not found.")
    asyncio.create_task(auto_delete(reply, msg))  # delete reply + user cmd (needs admin)


@app.on_message(filters.group & filters.command("genre"))
async def grp_genre(_, msg):
    await ensure_genres()
    key = " ".join(msg.command[1:]).lower().strip()
    gid = next((i for i, n in GENRES.items() if n.lower() == key), None)
    if not gid:
        text = "🎭 Genres:\n" + "\n".join(f"• {n}" for n in GENRES.values()) + "\n\nUse: /genre action"
    else:
        movies = await discover(gid)
        lines = [f"• {m['title']} ({m.get('release_date', '?')})" for m in movies]
        text = f"🎭 {GENRES[gid]} — OTT around now:\n" + ("\n".join(lines) or "None found.")
    reply = await msg.reply_text(text)
    asyncio.create_task(auto_delete(reply, msg))


async def health(_):
    return web.Response(text="OK")


async def main():
    # healthcheck server for Koyeb / Render / Heroku
    server = web.Application()
    server.router.add_get("/", health)
    server.router.add_get("/health", health)
    runner = web.AppRunner(server)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    await app.start()
    print("Bot started")
    await idle()
    await app.stop()
    await runner.cleanup()


LOOP.run_until_complete(main())
