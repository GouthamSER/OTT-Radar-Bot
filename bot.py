"""
OTT Radar Bot - Telegram movie & series OTT checker (India)
Idea & Dev: Goutham Josh (GouthamSER)
Helper: Claude (Anthropic)
"""
import os
import re
import html
import time
import asyncio
import datetime
import difflib
import httpx

# py3.12+/3.14: pyrogram needs a loop BEFORE import
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ---------- config ----------
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
TMDB = os.environ["TMDB_KEY"]
PORT = int(os.environ.get("PORT", 8000))
DELETE_AFTER = 60  # seconds, group only
FEED_HOUR = int(os.environ.get("FEED_HOUR", 9))  # daily feed time, IST hour (0-23)
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)  # for /feednow test cmd


def parse_chat(v):
    v = (v or "").strip()
    if not v:
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    return v if v.startswith("@") else "@" + v


FEED_TARGET = parse_chat(os.environ.get("FEED_CHANNEL"))  # -100123.. or @channel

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
LANGS = {
    "en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam",
    "kn": "Kannada", "mr": "Marathi", "bn": "Bengali", "pa": "Punjabi", "ko": "Korean",
    "ja": "Japanese", "zh": "Chinese", "es": "Spanish", "fr": "French", "de": "German",
    "it": "Italian", "th": "Thai", "ru": "Russian", "tr": "Turkish",
}
MENU_CMDS = ["start", "genre", "help"]
ALL_CMDS = MENU_CMDS + ["upcoming", "feednow"]
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
BOT_USER = None


# ---------- small helpers ----------
def esc(x):
    return html.escape(str(x or ""))


def today_ist():
    return datetime.datetime.now(IST).date()


def fmt_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d %b %Y (%a)")
    except Exception:
        return iso


def short_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%a %d %b")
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


def is_private(msg):
    return msg.chat.type == ChatType.PRIVATE


# ---------- TMDB (shared client + small TTL cache) ----------
_client = None
_cache = {}
CACHE_TTL = 600  # 10 min
CACHE_MAX = 500


def http():
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=15)
    return _client


async def tmdb(path, **params):
    key = (path, tuple(sorted(params.items())))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    try:
        r = await http().get(
            f"https://api.themoviedb.org/3{path}",
            params={"api_key": TMDB, **params},
        )
        data = r.json()
    except Exception:
        return {}
    if r.status_code == 200:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (time.time(), data)
    return data


async def ensure_genres():
    if not GENRES:
        g = await tmdb("/genre/movie/list")
        for x in g.get("genres", []):
            GENRES[x["id"]] = x["name"]


# ---------- unified item (movie / tv) ----------
def mk(m, kind):
    if kind == "movie":
        t, o, d = m.get("title"), m.get("original_title"), m.get("release_date")
    else:
        t, o, d = m.get("name"), m.get("original_name"), m.get("first_air_date")
    return {
        "id": m["id"],
        "kind": kind,
        "title": t or "",
        "orig": o or "",
        "date": d or "",
        "lang": m.get("original_language") or "",
        "pop": m.get("popularity", 0),
    }


def opt_label(it):
    y = it["date"][:4] or "????"
    lang = LANGS.get(it["lang"], it["lang"].upper())
    icon = "🎬" if it["kind"] == "movie" else "📺"
    return f"{icon} {it['title']} ({y})" + (f" · {lang}" if lang else "")


def cbdata(it):
    return f"{'m' if it['kind'] == 'movie' else 't'}:{it['id']}"


def choice_markup(items):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(opt_label(it), callback_data=cbdata(it))] for it in items]
    )


# ---------- search + spell check ----------
def norm(x):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (x or "").lower())).strip()


def split_year(q):
    """'jailer 2023' -> ('jailer', '2023')"""
    q = q.strip()
    m = re.search(r"\s+((?:19|20)\d{2})$", q)
    if m:
        return q[: m.start()].strip(), m.group(1)
    return q, None


def score(q, it):
    nq = norm(q)
    best = 0.0
    for t in (it["title"], it["orig"]):
        nt = norm(t)
        if nt:
            best = max(best, difflib.SequenceMatcher(None, nq, nt).ratio())
    return best


async def _search(kind, q, year=None, page=1):
    p = {"query": q, "page": page}
    if year:
        p["year" if kind == "movie" else "first_air_date_year"] = year
    res = (await tmdb(f"/search/{kind}", **p)).get("results", [])
    return [mk(m, kind) for m in res]


async def find_titles(raw):
    """returns (kind, items). kind: none | one | many | fuzzy"""
    q, year = split_year(raw)
    nq = norm(q)
    if not nq:
        return "none", []

    found = {}
    jobs = [_search(k, q, year, p) for k in ("movie", "tv") for p in (1, 2)]
    for res in await asyncio.gather(*jobs):
        for it in res:
            found[(it["kind"], it["id"])] = it

    def ranked():
        items = [(score(q, it), it) for it in found.values()]
        items.sort(key=lambda x: (x[0], x[1]["pop"]), reverse=True)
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
        jobs = [_search(k, v) for v in variants for k in ("movie", "tv")]
        for res in await asyncio.gather(*jobs):
            for it in res:
                found.setdefault((it["kind"], it["id"]), it)
        items = ranked()

    good = [(sc, it) for sc, it in items if sc >= 0.55]
    if not good:
        return "none", []
    exact = [it for sc, it in good if sc >= 0.999]
    close = [it for sc, it in good if 0.8 <= sc < 0.999]
    weak = [it for sc, it in good if sc < 0.8]

    if exact:
        if len(exact) == 1:
            return "one", exact
        return "many", (exact + close)[:5]
    cand = (close + weak)[:5]
    if len(cand) == 1 and good[0][0] >= 0.9:
        return "one", cand
    return "fuzzy", cand


# ---------- details + card ----------
async def get_detail(kind, mid):
    extra = "videos,watch/providers" + (",release_dates" if kind == "movie" else "")
    return await tmdb(f"/{kind}/{mid}", append_to_response=extra)


def clean_providers(lst):
    seen, out = set(), []
    for p in lst:
        n = p["provider_name"].replace(" with Ads", "").strip()
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def movie_status(d, wp):
    flat = clean_providers(wp.get("flatrate", []))
    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))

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
        return "✅ <b>Streaming now</b>\n📺 " + " • ".join(esc(x) for x in flat)
    if future_dig:
        head = (
            "🔥 <b>Releasing on OTT today</b>"
            if future_dig[0] == today
            else "⏳ <b>Coming to OTT soon</b>"
        )
        return (
            f"{head}\n"
            f"📅 {fmt_date(future_dig[0])} · {countdown(future_dig[0])}\n"
            "📺 Platform: <i>not announced yet</i>"
        )
    if rent:
        return "🛒 <b>Rent / Buy only</b>\n📺 " + " • ".join(esc(x) for x in rent)
    if past_dig:
        return (
            f"✅ <b>Released on OTT</b> ({fmt_date(past_dig[-1])})\n"
            "📺 Platform: <i>not listed yet</i>"
        )
    if theatre:
        first = min(theatre)
        if first <= today:
            return "🎥 <b>Running in theatres</b>\n🚫 <i>No OTT date yet</i>"
        return f"🎬 <b>Not released yet</b>\n🎟 Theatre release: {fmt_date(first)}"
    return "❓ <b>No OTT info yet</b>\n<i>Maybe not released in India</i>"


def tv_status(d, wp):
    flat = clean_providers(wp.get("flatrate", []))
    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))
    today = today_ist().isoformat()
    first = d.get("first_air_date") or ""
    nxt = d.get("next_episode_to_air") or {}
    last = d.get("last_episode_to_air") or {}
    lines = []

    if flat:
        lines.append("✅ <b>Streaming now</b>\n📺 " + " • ".join(esc(x) for x in flat))
    elif first and first > today:
        lines.append(
            f"⏳ <b>Premieres {fmt_date(first)}</b> · {countdown(first)}\n"
            "📺 Platform: <i>not announced yet</i>"
        )
    elif first == today:
        lines.append(
            "🔥 <b>Premieres today</b>\n📺 Platform: <i>not listed yet</i>"
        )
    elif rent:
        lines.append("🛒 <b>Rent / Buy only</b>\n📺 " + " • ".join(esc(x) for x in rent))
    else:
        nets = [n["name"] for n in d.get("networks", [])][:3]
        s = "📡 <b>Not on OTT in India (yet)</b>"
        if nets:
            s += "\n📺 Aired on: " + " • ".join(esc(n) for n in nets)
        lines.append(s)

    if last.get("air_date") and last["air_date"] <= today:
        lines.append(
            f"🆕 Latest: S{last.get('season_number', '?')}E{last.get('episode_number', '?')}"
            f" · {fmt_date(last['air_date'])}"
        )
    if nxt.get("air_date"):
        lines.append(
            f"⏭ Next: S{nxt.get('season_number', '?')}E{nxt.get('episode_number', '?')}"
            f" · {fmt_date(nxt['air_date'])} ({countdown(nxt['air_date'])})"
        )
    elif d.get("status") in ("Ended", "Canceled"):
        lines.append(f"🏁 {esc(d['status'])}")
    return "\n".join(lines)


def build_card(d, kind="movie"):
    """returns (caption_html, poster_url, button_rows)"""
    is_tv = kind == "tv"
    title = esc(d.get("name") if is_tv else d.get("title"))
    date = d.get("first_air_date") if is_tv else d.get("release_date")
    year = (date or "")[:4]
    head = (
        f"{'📺' if is_tv else '🎬'} <b>{title}</b>"
        + (f" ({year})" if year else "")
        + (" · <i>Series</i>" if is_tv else "")
    )

    meta = []
    if d.get("vote_count"):
        meta.append(f"⭐ {d['vote_average']:.1f}/10")
    if is_tv:
        ns, ne = d.get("number_of_seasons"), d.get("number_of_episodes")
        if ns:
            meta.append(
                f"📚 {ns} season{'s' if ns != 1 else ''}" + (f" · {ne} eps" if ne else "")
            )
    elif d.get("runtime"):
        h, m = divmod(d["runtime"], 60)
        meta.append(f"⏱ {h}h {m}m" if h else f"⏱ {m}m")
    meta_line = " • ".join(meta)

    genres = " • ".join(esc(g["name"]) for g in d.get("genres", []))
    genre_line = f"🎭 {genres}" if genres else ""

    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    status = tv_status(d, wp) if is_tv else movie_status(d, wp)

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
    if wp.get("link"):
        row.append(InlineKeyboardButton("📺 Where to watch", url=wp["link"]))
    return caption, poster, ([row] if row else [])


async def card_parts(kind, mid, buttons=True, note=""):
    d = await get_detail(kind, mid)
    if not (d.get("title") or d.get("name")):
        return None
    caption, poster, rows = build_card(d, kind)
    markup = InlineKeyboardMarkup(rows) if (buttons and rows) else None
    return caption + note, poster, markup


async def send_card(msg, kind, mid, buttons, note=""):
    parts = await card_parts(kind, mid, buttons, note)
    if not parts:
        return [await msg.reply_text("😕 Could not load. Try again.")]
    caption, poster, markup = parts
    if poster:
        try:
            return [await msg.reply_photo(poster, caption=caption, reply_markup=markup)]
        except Exception:
            pass
    return [
        await msg.reply_text(caption, reply_markup=markup, disable_web_page_preview=True)
    ]


NOT_FOUND = "😕 No movie or series found for <b>{}</b>\n<i>Check spelling and try again.</i>"


# ---------- discover / upcoming ----------
async def digital_dates(mid):
    rd = await tmdb(f"/movie/{mid}/release_dates")
    out = []
    for c in rd.get("results", []):
        if c["iso_3166_1"] == "IN":
            out += [r["release_date"][:10] for r in c["release_dates"] if r["type"] == 4]
    return sorted(out)


async def enrich_digital(items, lo, hi):
    """set it['ott'] = earliest India digital date inside [lo, hi] (iso) or None"""
    all_dates = await asyncio.gather(*[digital_dates(it["id"]) for it in items])
    for it, dates in zip(items, all_dates):
        it["ott"] = next((d for d in dates if lo <= d <= hi), None)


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
    return [mk(m, "movie") for m in res.get("results", [])[:10]]


async def window_data(lo, hi, n_movies=15, n_shows=10):
    """movies with India OTT date in [lo, hi] + series premiering on streaming"""
    mv, tv = await asyncio.gather(
        tmdb(
            "/discover/movie",
            region="IN",
            with_release_type=4,
            sort_by="popularity.desc",
            **{"release_date.gte": lo, "release_date.lte": hi},
        ),
        tmdb(
            "/discover/tv",
            watch_region="IN",
            with_watch_monetization_types="flatrate",
            sort_by="popularity.desc",
            **{"first_air_date.gte": lo, "first_air_date.lte": hi},
        ),
    )
    movies = [mk(m, "movie") for m in mv.get("results", [])[:n_movies]]
    await enrich_digital(movies, lo, hi)
    movies = sorted((m for m in movies if m.get("ott")), key=lambda x: x["ott"])
    shows = [mk(m, "tv") for m in tv.get("results", [])[:n_shows]]
    shows = sorted((s for s in shows if s["date"]), key=lambda x: x["date"])
    return movies, shows


async def upcoming_data(days=7):
    t = today_ist()
    return await window_data(t.isoformat(), (t + datetime.timedelta(days=days)).isoformat())


def upcoming_text(movies, shows, days=7):
    t = today_ist()
    e = t + datetime.timedelta(days=days)
    out = ["📅 <b>OTT this week</b>", f"<i>{t:%d %b} – {e:%d %b}</i>"]

    def line(it, d):
        lang = LANGS.get(it["lang"], it["lang"].upper())
        return (
            f"• <code>{short_date(d)}</code> {esc(it['title'])}"
            + (f" <i>({lang})</i>" if lang else "")
        )

    if movies:
        out += ["", "🎬 <b>Movies</b>"] + [line(m, m["ott"]) for m in movies]
    if shows:
        out += ["", "📺 <b>Series</b>"] + [line(s, s["date"]) for s in shows]
    if not movies and not shows:
        out += ["", "😕 <i>Nothing listed yet. TMDB adds OTT dates late, check again soon.</i>"]
    return "\n".join(out)


# ---------- misc UI ----------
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
        "<i>Find where any movie or series is streaming in India.</i>\n\n"
        "🎬 Type a <b>movie / series name</b> to check\n"
        "📅 Tap <b>This week on OTT</b> for new releases\n"
        "🎭 Or pick a <b>genre</b> 👇\n\n"
        "<i>Made with 💙 by Goutham Josh</i>"
    )


async def genre_keyboard():
    await ensure_genres()
    btns = [
        InlineKeyboardButton(f"{GENRE_EMOJI.get(gid, '🎞')} {name}", callback_data=f"g:{gid}")
        for gid, name in GENRES.items()
    ]
    rows = [[InlineKeyboardButton("📅 This week on OTT", callback_data="up")]]
    rows += [btns[i : i + 2] for i in range(0, len(btns), 2)]
    return InlineKeyboardMarkup(rows)


# ---------- PM ----------
@app.on_message(filters.private & filters.command(MENU_CMDS))
async def pm_menu(_, msg):
    name = msg.from_user.first_name if msg.from_user else "there"
    await msg.reply_text(welcome_text(name), reply_markup=await genre_keyboard())


@app.on_message(filters.private & filters.text & ~filters.command(ALL_CMDS))
async def pm_name(_, msg):
    text = re.sub(r"^/ott(@\w+)?\s*", "", msg.text.strip())
    status = await msg.reply_text("🔎 <i>Searching…</i>")
    kind, items = await find_titles(text)
    if kind == "none":
        return await status.edit_text(NOT_FOUND.format(esc(text)))
    if kind == "one":
        await send_card(msg, items[0]["kind"], items[0]["id"], buttons=True)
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
    await q.answer("⏳ Loading…" if data[:2] in ("m:", "t:") else None)

    if data == "back":
        await q.message.edit_text(
            welcome_text(q.from_user.first_name), reply_markup=await genre_keyboard()
        )

    elif data == "up":
        movies, shows = await upcoming_data()
        rows = [
            [InlineKeyboardButton(opt_label(it), callback_data=cbdata(it))]
            for it in (movies + shows)[:10]
        ]
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data="back")])
        await q.message.edit_text(
            upcoming_text(movies, shows), reply_markup=InlineKeyboardMarkup(rows)
        )

    elif data.startswith("g:"):
        await ensure_genres()
        gid = int(data[2:])
        movies = await discover(gid)
        rows = [[InlineKeyboardButton(opt_label(it), callback_data=cbdata(it))] for it in movies]
        rows.append([InlineKeyboardButton("⬅️ Back to genres", callback_data="back")])
        emoji = GENRE_EMOJI.get(gid, "🎞")
        text = (
            f"{emoji} <b>{esc(GENRES.get(gid, ''))}</b> — on OTT around now\n"
            + ("<i>Tap a movie 👇</i>" if movies else "😕 <i>Nothing found.</i>")
        )
        await q.message.edit_text(text, reply_markup=InlineKeyboardMarkup(rows))

    elif data[:2] in ("m:", "t:"):
        kind = "movie" if data[0] == "m" else "tv"
        await send_card(q.message, kind, int(data[2:]), buttons=True)


# ---------- /upcoming (PM + group) ----------
@app.on_message(filters.command("upcoming"))
async def upcoming_cmd(_, msg):
    status = await msg.reply_text("🔎 <i>Checking this week…</i>")
    movies, shows = await upcoming_data()
    text = upcoming_text(movies, shows)
    if is_private(msg):
        rows = [
            [InlineKeyboardButton(opt_label(it), callback_data=cbdata(it))]
            for it in (movies + shows)[:10]
        ]
        await status.edit_text(
            text, reply_markup=InlineKeyboardMarkup(rows) if rows else None
        )
    else:
        await status.edit_text(text)
        asyncio.create_task(auto_delete(status, msg))


# ---------- GROUP ----------
@app.on_message(filters.group & filters.command(["start", "help"]))
async def grp_help(_, msg):
    reply = await msg.reply_text(
        "📡 <b>OTT Radar</b>\n\n"
        "🎬 <code>/ott name</code> — movie or series OTT status\n"
        "📅 <code>/upcoming</code> — OTT releases this week\n"
        "🎭 <code>/genre action</code> — OTT releases by genre\n\n"
        "<i>Open my PM for buttons & easy search 👇</i>"
    )
    asyncio.create_task(auto_delete(reply, msg))


@app.on_message(filters.group & filters.command("ott"))
async def grp_ott(_, msg):
    name = " ".join(msg.command[1:]).strip()
    if not name:
        reply = await msg.reply_text("ℹ️ Use: <code>/ott movie or series name</code>")
        return asyncio.create_task(auto_delete(reply, msg))

    status = await msg.reply_text("🔎 <i>Searching…</i>")
    kind, items = await find_titles(name)
    if kind == "none":
        await status.edit_text(NOT_FOUND.format(esc(name)))
        sent = [status]
    elif kind == "fuzzy":
        lines = "\n".join(f"• {esc(opt_label(it))}" for it in items)
        await status.edit_text(
            f"🔍 No exact match for <i>{esc(name)}</i>\n"
            f"<b>Did you mean:</b>\n{lines}\n\n<i>Try again with the right name.</i>"
        )
        sent = [status]
    else:
        note = ""
        if kind == "many":
            others = "\n".join(f"• {esc(opt_label(it))}" for it in items[1:])
            note = f"\n\n🔀 <b>Other matches</b>\n{others}"
            if BOT_USER:
                note += f"\n👉 Pick exact one in PM: t.me/{BOT_USER}"
        sent = await send_card(
            msg, items[0]["kind"], items[0]["id"], buttons=False, note=note
        )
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
        t = today_ist()
        await enrich_digital(
            movies,
            (t - datetime.timedelta(days=30)).isoformat(),
            (t + datetime.timedelta(days=30)).isoformat(),
        )
        lines = [
            f"🎬 {esc(m['title'])} — {fmt_date(m.get('ott') or m['date'])}" for m in movies
        ]
        text = (
            f"{GENRE_EMOJI.get(gid, '🎞')} <b>{esc(GENRES[gid])}</b> — on OTT around now\n\n"
            + ("\n".join(lines) or "😕 <i>Nothing found.</i>")
        )
    reply = await msg.reply_text(text)
    asyncio.create_task(auto_delete(reply, msg))


# ---------- daily channel feed ----------
async def post_feed(chat):
    """post today's new OTT releases to channel. returns count posted"""
    iso = today_ist().isoformat()
    movies, shows = await window_data(iso, iso, n_movies=12, n_shows=4)
    items = movies[:6] + shows[:4]
    if not items:
        return 0

    head = f"🆕 <b>New on OTT today</b>\n<i>{today_ist():%A, %d %b %Y}</i>\n\n"
    head += "\n".join(f"• {esc(opt_label(it))}" for it in items)
    if BOT_USER:
        head += f"\n\n🤖 Check any title: t.me/{BOT_USER}"
    await app.send_message(chat, head, disable_web_page_preview=True)

    for it in items:
        parts = await card_parts(it["kind"], it["id"], buttons=True)
        if not parts:
            continue
        caption, poster, markup = parts
        try:
            if poster:
                await app.send_photo(chat, poster, caption=caption, reply_markup=markup)
            else:
                await app.send_message(
                    chat, caption, reply_markup=markup, disable_web_page_preview=True
                )
        except Exception as e:
            print("Feed card error:", e)
        await asyncio.sleep(2)  # stay under flood limits
    return len(items)


def next_run():
    now = datetime.datetime.now(IST)
    run = now.replace(hour=FEED_HOUR, minute=0, second=0, microsecond=0)
    if run <= now:
        run += datetime.timedelta(days=1)
    return run


async def feed_loop():
    print(f"Daily feed on: {FEED_TARGET} at {FEED_HOUR:02d}:00 IST")
    while True:
        run = next_run()
        await asyncio.sleep((run - datetime.datetime.now(IST)).total_seconds())
        try:
            n = await post_feed(FEED_TARGET)
            print(f"Feed posted {n} items")
        except Exception as e:
            print("Feed error:", e)
        await asyncio.sleep(60)


@app.on_message(filters.private & filters.command("feednow"))
async def feed_now(_, msg):
    if not OWNER_ID or not msg.from_user or msg.from_user.id != OWNER_ID:
        return await msg.reply_text("🚫 Owner only. Set <code>OWNER_ID</code> env.")
    if not FEED_TARGET:
        return await msg.reply_text("ℹ️ Set <code>FEED_CHANNEL</code> env first.")
    try:
        n = await post_feed(FEED_TARGET)
    except Exception as e:
        return await msg.reply_text(f"❌ Feed failed: <code>{esc(e)}</code>")
    await msg.reply_text(
        f"✅ Posted {n} item(s)." if n else "😕 Nothing releasing on OTT today."
    )


# ---------- run ----------
async def health(_):
    return web.Response(text="OK")


async def main():
    global BOT_USER
    # healthcheck server for Koyeb / Render / Heroku
    server = web.Application()
    server.router.add_get("/", health)
    server.router.add_get("/health", health)
    runner = web.AppRunner(server)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    await app.start()
    BOT_USER = (await app.get_me()).username
    print("Bot started")
    feed_task = asyncio.create_task(feed_loop()) if FEED_TARGET else None
    await idle()
    if feed_task:
        feed_task.cancel()
    await app.stop()
    await runner.cleanup()


if __name__ == "__main__":
    LOOP.run_until_complete(main())
