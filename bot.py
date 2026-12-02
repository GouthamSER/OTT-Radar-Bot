"""
OTT Radar Bot - Telegram movie OTT checker (India)
Idea & Dev: Goutham Josh (GouthamSER)
Helper: Claude (Anthropic)
"""
import os
import re
import html
import difflib
import asyncio
import datetime
import httpx

# py3.12+/3.14: pyrogram needs a loop BEFORE import
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
PORT = int(os.environ.get("PORT", 8000))
TMDB = os.environ["TMDB_KEY"]
DELETE_AFTER = 60  # seconds, group only

app = Client(
    "ottbot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
    parse_mode=ParseMode.HTML,
)

GENRES = {}  # id -> name
GENRE_EMOJI = {
    28: "💥", 12: "🧭", 16: "🎨", 35: "😂", 80: "🕵️", 99: "🎥", 18: "🎭",
    10751: "👨‍👩‍👧", 14: "🧙", 36: "📜", 27: "👻", 10402: "🎵", 9648: "🔍",
    10749: "💕", 878: "🚀", 10770: "📺", 53: "😱", 10752: "⚔️", 37: "🤠",
}
PM_CMDS = ["start", "genre", "help"]
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
BOT_USER = None


# ---------- helpers ----------
def esc(x):
    return html.escape(str(x or ""))


def today_ist():
    return datetime.datetime.now(IST).date()


def fmt_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d %b %Y (%a)")
    except Exception:
        return iso


def countdown(iso):
    try:
        n = (datetime.date.fromisoformat(iso) - today_ist()).days
    except Exception:
        return ""
    if n == 0:
        return "🔥 today"
    if n == 1:
        return "🔥 tomorrow"
    return f"in {n} days"


async def tmdb(path, **params):
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(
                f"https://api.themoviedb.org/3{path}",
                params={"api_key": TMDB, **params},
            )
            return r.json()
    except Exception:
        return {}


async def ensure_genres():
    if not GENRES:
        g = await tmdb("/genre/movie/list")
        for x in g.get("genres", []):
            GENRES[x["id"]] = x["name"]


LANGS = {
    "en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam",
    "kn": "Kannada", "mr": "Marathi", "bn": "Bengali", "pa": "Punjabi", "ko": "Korean",
    "ja": "Japanese", "zh": "Chinese", "es": "Spanish", "fr": "French", "de": "German",
    "it": "Italian", "th": "Thai", "ru": "Russian", "tr": "Turkish",
}


def norm(x):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (x or "").lower())).strip()


def split_year(q):
    """'jailer 2023' -> ('jailer', '2023')"""
    q = q.strip()
    m = re.search(r"\s+((?:19|20)\d{2})$", q)
    if m:
        return q[: m.start()].strip(), m.group(1)
    return q, None


def score(q, m):
    nq = norm(q)
    best = 0.0
    for t in (m.get("title"), m.get("original_title")):
        nt = norm(t)
        if nt:
            best = max(best, difflib.SequenceMatcher(None, nq, nt).ratio())
    return best


async def _search(q, year=None, page=1):
    p = {"query": q, "page": page}
    if year:
        p["year"] = year
    return (await tmdb("/search/movie", **p)).get("results", [])


async def find_movies(raw):
    """returns (kind, items). kind: none | one | many | fuzzy"""
    q, year = split_year(raw)
    nq = norm(q)
    if not nq:
        return "none", []

    found = {}
    for res in await asyncio.gather(_search(q, year, 1), _search(q, year, 2)):
        for m in res:
            found[m["id"]] = m

    def ranked():
        items = [(score(q, m), m) for m in found.values()]
        items.sort(key=lambda x: (x[0], x[1].get("popularity", 0)), reverse=True)
        return items

    items = ranked()
    if not items or items[0][0] < 0.8:
        # spell check fallback: collapsed repeated letters + shorter prefixes
        variants = {re.sub(r"(.)\1+", r"\1", nq)}
        for L in (len(nq) - 1, len(nq) - 2, -(-len(nq) * 6 // 10)):
            if L >= 3:
                variants.add(nq[:L].strip())
        variants.discard(nq)
        variants.discard("")
        for res in await asyncio.gather(*[_search(v) for v in variants]):
            for m in res:
                found.setdefault(m["id"], m)
        items = ranked()

    good = [(sc, m) for sc, m in items if sc >= 0.55]
    if not good:
        return "none", []
    exact = [m for sc, m in good if sc >= 0.999]
    close = [m for sc, m in good if 0.8 <= sc < 0.999]
    weak = [m for sc, m in good if sc < 0.8]

    if exact:
        if len(exact) == 1:
            return "one", exact
        return "many", (exact + close)[:5]
    cand = (close + weak)[:5]
    if len(cand) == 1 and good[0][0] >= 0.9:
        return "one", cand
    return "fuzzy", cand


def opt_label(m):
    y = (m.get("release_date") or "")[:4] or "????"
    code = m.get("original_language") or ""
    lang = LANGS.get(code, code.upper())
    return f"{m.get('title')} ({y})" + (f" · {lang}" if lang else "")


def choice_markup(items):
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎬 " + opt_label(m), callback_data=f"m:{m['id']}")]
            for m in items
        ]
    )


async def get_movie(mid):
    return await tmdb(
        f"/movie/{mid}", append_to_response="videos,watch/providers,release_dates"
    )


def clean_providers(lst):
    seen, out = set(), []
    for p in lst:
        n = p["provider_name"].replace(" with Ads", "").strip()
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def build_card(d):
    """returns (caption_html, poster_url, button_rows)"""
    title = esc(d.get("title"))
    year = (d.get("release_date") or "")[:4]
    head = f"🎬 <b>{title}</b>" + (f" ({year})" if year else "")

    meta = []
    if d.get("vote_count"):
        meta.append(f"⭐ {d['vote_average']:.1f}/10")
    if d.get("runtime"):
        h, m = divmod(d["runtime"], 60)
        meta.append(f"⏱ {h}h {m}m" if h else f"⏱ {m}m")
    meta_line = " • ".join(meta)

    genres = " • ".join(esc(g["name"]) for g in d.get("genres", []))
    genre_line = f"🎭 {genres}" if genres else ""

    # ---- OTT status (India) ----
    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    flat = clean_providers(wp.get("flatrate", []))
    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))
    jw_link = wp.get("link")

    digital, theatre = [], []
    for c in d.get("release_dates", {}).get("results", []):
        if c["iso_3166_1"] == "IN":
            for r in c["release_dates"]:
                dt = r["release_date"][:10]
                if r["type"] == 4:
                    digital.append(dt)
                elif r["type"] in (2, 3):
                    theatre.append(dt)
    today = today_ist().isoformat()
    future_dig = sorted(x for x in digital if x >= today)
    past_dig = sorted(x for x in digital if x < today)

    if flat:
        status = "✅ <b>Streaming now</b>\n📺 " + " • ".join(esc(x) for x in flat)
    elif future_dig:
        status = (
            "⏳ <b>Coming to OTT soon</b>\n"
            f"📅 {fmt_date(future_dig[0])} · {countdown(future_dig[0])}\n"
            "📺 Platform: <i>not announced yet</i>"
        )
    elif rent:
        status = "🛒 <b>Rent / Buy only</b>\n📺 " + " • ".join(esc(x) for x in rent)
    elif past_dig:
        status = (
            f"✅ <b>Released on OTT</b> ({fmt_date(past_dig[-1])})\n"
            "📺 Platform: <i>not listed yet</i>"
        )
    elif theatre:
        first = min(theatre)
        if first <= today:
            status = "🎥 <b>Running in theatres</b>\n🚫 <i>No OTT date yet</i>"
        else:
            status = (
                "🎬 <b>Not released yet</b>\n"
                f"🎟 Theatre release: {fmt_date(first)}"
            )
    else:
        status = "❓ <b>No OTT info yet</b>\n<i>Maybe not released in India</i>"

    ov = (d.get("overview") or "").strip()
    if len(ov) > 220:
        ov = ov[:217].rsplit(" ", 1)[0] + "…"
    ov_line = f"<i>{esc(ov)}</i>" if ov else ""

    parts = [head, meta_line, genre_line, "", status]
    if ov_line:
        parts += ["", ov_line]
    caption = "\n".join(p for i, p in enumerate(parts) if p or parts[i - 1] != "")
    caption = caption[:1020]

    poster = (
        f"https://image.tmdb.org/t/p/w500{d['poster_path']}"
        if d.get("poster_path")
        else None
    )

    row = []
    yt = next(
        (
            v["key"]
            for v in d.get("videos", {}).get("results", [])
            if v.get("site") == "YouTube" and v.get("type") == "Trailer"
        ),
        None,
    )
    if yt:
        row.append(InlineKeyboardButton("▶️ Trailer", url=f"https://youtu.be/{yt}"))
    if jw_link:
        row.append(InlineKeyboardButton("📺 Where to watch", url=jw_link))
    rows = [row] if row else []
    return caption, poster, rows


async def send_card(msg, mid, buttons, note=""):
    d = await get_movie(mid)
    if not d.get("title"):
        return [await msg.reply_text("😕 Could not load movie. Try again.")]
    caption, poster, rows = build_card(d)
    caption += note
    markup = InlineKeyboardMarkup(rows) if (buttons and rows) else None
    if poster:
        try:
            return [await msg.reply_photo(poster, caption=caption, reply_markup=markup)]
        except Exception:
            pass
    return [
        await msg.reply_text(
            caption, reply_markup=markup, disable_web_page_preview=True
        )
    ]


NOT_FOUND = "😕 No movie found for <b>{}</b>\n<i>Check spelling and try again.</i>"


async def discover(gid):
    today = today_ist()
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


def welcome_text(name):
    return (
        f"👋 Hey <b>{esc(name)}</b>!\n\n"
        "📡 <b>OTT Radar</b>\n"
        "<i>Find where any movie is streaming in India.</i>\n\n"
        "🎬 Type a <b>movie name</b> to check\n"
        "🎭 Or pick a <b>genre</b> below 👇\n\n"
        "<i>Made with 💙 by Goutham Josh</i>"
    )


async def genre_keyboard():
    await ensure_genres()
    btns = [
        InlineKeyboardButton(f"{GENRE_EMOJI.get(gid, '🎞')} {name}", callback_data=f"g:{gid}")
        for gid, name in GENRES.items()
    ]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    return InlineKeyboardMarkup(rows)


# ---------- PM ----------
@app.on_message(filters.private & filters.command(PM_CMDS))
async def pm_menu(_, msg):
    name = msg.from_user.first_name if msg.from_user else "there"
    await msg.reply_text(welcome_text(name), reply_markup=await genre_keyboard())


@app.on_message(filters.private & filters.text & ~filters.command(PM_CMDS))
async def pm_name(_, msg):
    text = re.sub(r"^/ott(@\w+)?\s*", "", msg.text.strip())
    status = await msg.reply_text("🔎 <i>Searching…</i>")
    kind, items = await find_movies(text)
    if kind == "none":
        return await status.edit_text(NOT_FOUND.format(esc(text)))
    if kind == "one":
        await send_card(msg, items[0]["id"], buttons=True)
        return await status.delete()
    if kind == "many":
        head = (
            f"🤔 <b>{len(items)} matches</b> for <i>{esc(text)}</i>\n"
            "<i>Tap the one you want 👇</i>"
        )
    else:
        head = f"🔍 No exact match for <i>{esc(text)}</i>\n<b>Did you mean</b> 👇"
    await status.edit_text(head, reply_markup=choice_markup(items))


@app.on_callback_query()
async def cb(_, q):
    # buttons only work in PM
    if q.message.chat.type != ChatType.PRIVATE:
        return await q.answer()
    data = q.data
    await q.answer("🎬 Loading…" if data.startswith("m:") else None)

    if data == "back":
        await q.message.edit_text(
            welcome_text(q.from_user.first_name), reply_markup=await genre_keyboard()
        )

    elif data.startswith("g:"):
        await ensure_genres()
        gid = int(data[2:])
        movies = await discover(gid)
        rows = [
            [
                InlineKeyboardButton(
                    f"🎬 {m['title']} ({m.get('release_date', '????')[:4]})",
                    callback_data=f"m:{m['id']}",
                )
            ]
            for m in movies
        ]
        rows.append([InlineKeyboardButton("⬅️ Back to genres", callback_data="back")])
        emoji = GENRE_EMOJI.get(gid, "🎞")
        text = (
            f"{emoji} <b>{esc(GENRES.get(gid, ''))}</b> — on OTT around now\n"
            + ("<i>Tap a movie 👇</i>" if movies else "😕 <i>Nothing found.</i>")
        )
        await q.message.edit_text(text, reply_markup=InlineKeyboardMarkup(rows))

    elif data.startswith("m:"):
        await send_card(q.message, int(data[2:]), buttons=True)


# ---------- GROUP ----------
@app.on_message(filters.group & filters.command(["start", "help"]))
async def grp_help(_, msg):
    reply = await msg.reply_text(
        "📡 <b>OTT Radar</b>\n\n"
        "🎬 <code>/ott movie name</code> — check OTT status\n"
        "🎭 <code>/genre action</code> — OTT releases by genre\n\n"
        "<i>Open my PM for buttons & easy search 👇</i>"
    )
    asyncio.create_task(auto_delete(reply, msg))


@app.on_message(filters.group & filters.command("ott"))
async def grp_ott(_, msg):
    name = " ".join(msg.command[1:]).strip()
    if not name:
        reply = await msg.reply_text("ℹ️ Use: <code>/ott movie name</code>")
        return asyncio.create_task(auto_delete(reply, msg))

    status = await msg.reply_text("🔎 <i>Searching…</i>")
    kind, items = await find_movies(name)
    if kind == "none":
        await status.edit_text(NOT_FOUND.format(esc(name)))
        sent = [status]
    elif kind == "fuzzy":
        lines = "\n".join(f"• {esc(opt_label(m))}" for m in items)
        await status.edit_text(
            f"🔍 No exact match for <i>{esc(name)}</i>\n"
            f"<b>Did you mean:</b>\n{lines}\n\n<i>Try again with the right name.</i>"
        )
        sent = [status]
    else:
        note = ""
        if kind == "many":
            others = "\n".join(f"• {esc(opt_label(m))}" for m in items[1:])
            note = f"\n\n🔀 <b>Other matches</b>\n{others}"
            if BOT_USER:
                note += f"\n👉 Pick exact one in PM: t.me/{BOT_USER}"
        sent = await send_card(msg, items[0]["id"], buttons=False, note=note)
        await status.delete()
    # delete reply + user cmd after 60s (needs admin)
    asyncio.create_task(auto_delete(*sent, msg))


@app.on_message(filters.group & filters.command("genre"))
async def grp_genre(_, msg):
    await ensure_genres()
    key = " ".join(msg.command[1:]).lower().strip()
    gid = next((i for i, n in GENRES.items() if n.lower() == key), None)
    if not gid:
        text = (
            "🎭 <b>Genres</b>\n"
            + "\n".join(f"{GENRE_EMOJI.get(i, '🎞')} {esc(n)}" for i, n in GENRES.items())
            + "\n\nUse: <code>/genre action</code>"
        )
    else:
        movies = await discover(gid)
        lines = [f"🎬 {esc(m['title'])} — {fmt_date(m.get('release_date', ''))}" for m in movies]
        text = (
            f"{GENRE_EMOJI.get(gid, '🎞')} <b>{esc(GENRES[gid])}</b> — on OTT around now\n\n"
            + ("\n".join(lines) or "😕 <i>Nothing found.</i>")
        )
    reply = await msg.reply_text(text)
    asyncio.create_task(auto_delete(reply, msg))


# ---------- run ----------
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
    global BOT_USER
    BOT_USER = (await app.get_me()).username
    print("Bot started")
    await idle()
    await app.stop()
    await runner.cleanup()


if __name__ == "__main__":
    LOOP.run_until_complete(main())
