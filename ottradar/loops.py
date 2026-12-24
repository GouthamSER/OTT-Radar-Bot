"""Background loops: daily channel feed (with platform summary & dedup), watchlist, self-ping."""
import asyncio
import datetime
from pyrogram.errors import ChannelInvalid, ChannelPrivate, FloodWait, PeerIdInvalid
from ottradar.cards import card_parts, order_items, push
from ottradar.config import CHECK_HOURS, FEED_HOUR, FEED_TARGET, GROUP_LANG, IST, PING_MINUTES, SELF_URL
from ottradar.storage import META, WATCH, alert, save_meta, short_err
from ottradar.texts import esc, today_ist, tx
from ottradar.tmdb import clean_providers, get_detail, http, opt_label, window_data
from ottradar.watch import check_watch


async def _send_safe(coro_fn):
    try:
        return await coro_fn()
    except FloodWait as fw:
        await asyncio.sleep(fw.value + 1)
        return await coro_fn()


async def ensure_chat(app, chat):
    """Make Telegram resolve the feed channel (peer cache is empty after every restart)."""
    try:
        await app.get_chat(chat)
    except (PeerIdInvalid, ChannelInvalid, ChannelPrivate, KeyError, ValueError) as e:
        raise RuntimeError(
            f"Bot cannot see feed channel {chat}. Add the bot as channel ADMIN "
            f"with 'Post messages' permission, and check FEED_CHANNEL id "
            f"(-100... or @username). [{type(e).__name__}]"
        ) from e


async def post_feed(app, chat, get_bot_user):
    """Post today's new OTT releases to channel with platform names in summary."""
    await ensure_chat(app, chat)
    lang = GROUP_LANG
    iso = today_ist().isoformat()
    movies, shows = await window_data(iso, iso, n_movies=12, n_shows=4, ml=(lang == "ml"))
    items = order_items(movies, [], lang)[:6] + shows[:4]
    if not items:
        return 0

    details = await asyncio.gather(*[get_detail(it["kind"], it["id"], lang) for it in items])
    summary_lines = []
    for it, d in zip(items, details):
        wp = (d or {}).get("watch/providers", {}).get("results", {}).get("IN", {})
        flat = clean_providers(wp.get("flatrate", []))
        plat_txt = f" — <b>{esc(', '.join(flat[:2]))}</b>" if flat else ""
        summary_lines.append(f"• {esc(opt_label(it, lang))}{plat_txt}")

    head = tx(lang, "feed_head") + f"\n<i>{today_ist():%A, %d %b %Y}</i>\n\n"
    head += "\n".join(summary_lines)
    bot_user = get_bot_user()
    if bot_user:
        head += tx(lang, "feed_bot", u=bot_user)
    await _send_safe(lambda: app.send_message(chat, head, disable_web_page_preview=True))

    for it in items:
        parts = await card_parts(it["kind"], it["id"], buttons=True, lang=lang)
        if not parts:
            continue
        try:
            await _send_safe(lambda p=parts: push(app, chat, *p))
        except Exception as e:
            print("Feed card error:", e)
        await asyncio.sleep(2)
    return len(items)


async def feed_once(app, chat, get_bot_user, force=False):
    """Post daily feed with same-day duplicate guard. Returns None if already posted."""
    today = today_ist().isoformat()
    if not force and META.get("last_feed") == today:
        return None
    n = await post_feed(app, chat, get_bot_user)
    META["last_feed"] = today
    await save_meta()
    return n


def next_run():
    now = datetime.datetime.now(IST)
    run = now.replace(hour=FEED_HOUR, minute=0, second=0, microsecond=0)
    if run <= now:
        run += datetime.timedelta(days=1)
    return run


async def feed_loop(app, get_bot_user):
    print(f"Daily feed on: {FEED_TARGET} at {FEED_HOUR:02d}:00 IST")
    last, now = META.get("last_feed"), datetime.datetime.now(IST)
    if last and last < now.date().isoformat() and now.hour >= FEED_HOUR:
        try:
            n = await feed_once(app, FEED_TARGET, get_bot_user)
            print(f"Feed catch-up posted {n} items")
        except Exception as e:
            print("Feed catch-up error:", e)
            await alert("feed", f"Daily feed failed:\n<code>{short_err(e)}</code>")
    while True:
        run = next_run()
        delay = max(1.0, (run - datetime.datetime.now(IST)).total_seconds())
        await asyncio.sleep(delay)
        try:
            n = await feed_once(app, FEED_TARGET, get_bot_user)
            print(f"Feed posted {n} items")
        except Exception as e:
            print("Feed error:", e)
            await alert("feed", f"Daily feed failed:\n<code>{short_err(e)}</code>")
        await asyncio.sleep(60)


async def watch_loop(app):
    await asyncio.sleep(90)
    while True:
        try:
            if WATCH:
                await check_watch(app)
        except Exception as e:
            print("Watch error:", e)
            await alert("watch", f"Watchlist check failed:\n<code>{short_err(e)}</code>")
        await asyncio.sleep(CHECK_HOURS * 3600)


async def ping_loop():
    """Hit our own public /health so free hosts (Koyeb/Render) do not sleep."""
    print(f"Self-ping on: {SELF_URL}/health every {PING_MINUTES} min")
    await asyncio.sleep(60)
    while True:
        try:
            await http().get(SELF_URL + "/health", timeout=15)
        except Exception as e:
            print("Self-ping failed:", e)
        await asyncio.sleep(PING_MINUTES * 60)
