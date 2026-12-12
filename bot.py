"""
OTT Radar Bot - Telegram movie & series OTT checker (India)
Idea & Dev: Goutham Josh (GouthamSER)
Helper: Claude (Anthropic)
"""
import os
import re
import json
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
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

# ---------- config ----------
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
TMDB = os.environ["TMDB_KEY"]
PORT = int(os.environ.get("PORT", 8000))
DELETE_AFTER = 60  # seconds, group only
FEED_HOUR = int(os.environ.get("FEED_HOUR", 9))  # daily feed time, IST hour (0-23)
# admins (comma separated Telegram user ids): /feednow + OTT notify (PM only)
ADMINS = {int(x) for x in re.findall(r"\d+", os.environ.get("OWNER_ID", ""))}
CHECK_HOURS = int(os.environ.get("CHECK_HOURS", 6))  # how often to check watchlist
WATCH_FILE = os.environ.get("WATCH_FILE", "watchlist.json")
PREFS_FILE = os.environ.get("PREFS_FILE", "prefs.json")  # per-user language
# MongoDB (optional). Set MONGO_URI to keep watchlist + language across redeploys.
MONGO_URI = (os.environ.get("MONGO_URI") or os.environ.get("MONGODB_URI") or "").strip()
MONGO_DB = os.environ.get("MONGO_DB", "ottradar")
META_FILE = os.environ.get("META_FILE", "meta.json")  # last feed date etc
GROUPS_FILE = os.environ.get("GROUPS_FILE", "groups.json")  # per-group settings
PING_MINUTES = int(os.environ.get("PING_MINUTES", 10))
ALERT_COOLDOWN = 3600  # same admin alert at most once per hour
DELETE_CYCLE = [30, 60, 120, 0]  # group auto-delete choices (0 = off)


def detect_self_url():
    """public URL of this service, pinged to keep free hosts awake"""
    u = os.environ.get("SELF_URL") or os.environ.get("RENDER_EXTERNAL_URL") or ""
    if not u and os.environ.get("KOYEB_PUBLIC_DOMAIN"):
        u = "https://" + os.environ["KOYEB_PUBLIC_DOMAIN"]
    return u.strip().rstrip("/")


SELF_URL = detect_self_url()
# language for groups + channel feed: en | ml
GROUP_LANG = "ml" if os.environ.get("GROUP_LANG", "en").strip().lower() in ("ml", "mal", "malayalam") else "en"


def is_admin(uid):
    return uid in ADMINS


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

GENRES = {"en": {}, "ml": {}}  # lang -> {id: name}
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
LANGS_ML = {
    "ml": "മലയാളം", "ta": "തമിഴ്", "hi": "ഹിന്ദി", "te": "തെലുങ്ക്", "kn": "കന്നഡ",
    "en": "ഇംഗ്ലീഷ്", "ko": "കൊറിയൻ", "ja": "ജാപ്പനീസ്", "es": "സ്പാനിഷ്",
}
MENU_CMDS = ["start", "genre", "help"]
ALL_CMDS = MENU_CMDS + [
    "upcoming", "feednow", "notify", "watchlist", "lang", "malayalam", "tamil", "settings",
]
REGIONAL = {"ml": "🌴", "ta": "🪔"}  # one-tap "this week" language lists
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
BOT_USER = None

# ---------- language (English / Malayalam) ----------
T = {
    "en": {
        "streaming": "✅ <b>Streaming now</b>",
        "today_ott": "🔥 <b>Releasing on OTT today</b>",
        "soon": "⏳ <b>Coming to OTT soon</b>",
        "plat_na": "📺 Platform: <i>not announced yet</i>",
        "plat_unlisted": "📺 Platform: <i>not listed yet</i>",
        "rent": "🛒 <b>Rent / Buy only</b>",
        "released_ott": "✅ <b>Released on OTT</b> ({d})",
        "in_theatre": "🎥 <b>Running in theatres</b>",
        "no_ott_date": "🚫 <i>No OTT date yet</i>",
        "not_released": "🎬 <b>Not released yet</b>",
        "theatre_rel": "🎟 Theatre release: {d}",
        "no_info": "❓ <b>No OTT info yet</b>",
        "no_info2": "<i>Maybe not released in India</i>",
        "premieres": "⏳ <b>Premieres {d}</b> · {c}",
        "premieres_today": "🔥 <b>Premieres today</b>",
        "not_on_ott": "📡 <b>Not on OTT in India (yet)</b>",
        "aired_on": "📺 Aired on: {x}",
        "latest": "🆕 Latest: S{s}E{e} · {d}",
        "next": "⏭ Next: S{s}E{e} · {d} ({c})",
        "ended": "🏁 Ended",
        "canceled": "🏁 Canceled",
        "series_tag": "Series",
        "seasons": "📚 {n} season{s}",
        "eps": " · {n} eps",
        "trailer": "▶️ Trailer",
        "watch": "📺 Where to watch",
        "notify_btn": "🔔 Notify me when on OTT",
        "cd_today": "🔥 today",
        "cd_tom": "🔥 tomorrow",
        "cd_days": "in {n} days",
        "searching": "🔎 <i>Searching…</i>",
        "not_found": "😕 No movie or series found for <b>{q}</b>\n<i>Check spelling and try again.</i>",
        "matches": "🤔 <b>{n} matches</b> for <i>{q}</i>\n<i>Tap the one you want 👇</i>",
        "fuzzy": "🔍 No exact match for <i>{q}</i>\n<b>Did you mean</b> 👇",
        "fuzzy_grp": "🔍 No exact match for <i>{q}</i>\n<b>Did you mean:</b>\n{lines}\n\n<i>Try again with the right name.</i>",
        "other_matches": "\n\n🔀 <b>Other matches</b>\n{lines}",
        "pick_pm": "\n👉 Pick exact one in PM: t.me/{u}",
        "up_title": "📅 <b>OTT this week</b>",
        "sec_movies": "🎬 <b>Movies</b>",
        "sec_series": "📺 <b>Series</b>",
        "sec_ml": "🌴 <b>Malayalam</b>",
        "up_empty": "😕 <i>Nothing listed yet. TMDB adds OTT dates late, check again soon.</i>",
        "up_checking": "🔎 <i>Checking this week…</i>",
        "btn_up": "📅 This week on OTT",
        "btn_back": "⬅️ Back",
        "btn_back_genres": "⬅️ Back to genres",
        "btn_lang": "🌐 Language",
        "genre_head": "{e} <b>{g}</b> — on OTT around now\n",
        "tap": "<i>Tap a movie 👇</i>",
        "nothing": "😕 <i>Nothing found.</i>",
        "loading": "⏳ Loading…",
        "could_not": "😕 Could not load. Try again.",
        "lang_pick": "🌐 <b>Choose language</b>\nഭാഷ തിരഞ്ഞെടുക്കൂ",
        "lang_set": "✅ English",
        "admin_extra": "🔔 <b>/notify name</b> — OTT alert in PM <i>(admin)</i>\n",
        "welcome": "👋 Hey <b>{name}</b>!\n\n📡 <b>OTT Radar</b>\n<i>Find where any movie or series is streaming in India.</i>\n\n🎬 Type a <b>movie / series name</b> to check\n📅 Tap <b>This week on OTT</b> for new releases\n🎭 Or pick a <b>genre</b> 👇\n{extra}\n<i>Made with 💙 by Goutham Josh</i>",
        "grp_help": "📡 <b>OTT Radar</b>\n\n🎬 <code>/ott name</code> — movie or series OTT status\n📅 <code>/upcoming</code> — OTT releases this week\n🌴 <code>/malayalam</code> · 🪔 <code>/tamil</code> — this week by language\n🎭 <code>/genre action</code> — OTT releases by genre\n⚙️ <code>/settings</code> — group admins only\n\n<i>Open my PM for buttons & easy search 👇</i>",
        "ott_usage": "ℹ️ Use: <code>/ott movie or series name</code>",
        "genres_head": "🎭 <b>Genres</b>\n",
        "genres_use": "\n\nUse: <code>/genre action</code>",
        "feed_head": "🆕 <b>New on OTT today</b>",
        "feed_bot": "\n\n🤖 Check any title: t.me/{u}",
        "al_head": "🔔 <b>OTT alert</b>",
        "al_live": "✅ <b>Now streaming</b> on {x}",
        "al_date": "⏳ <b>OTT date announced</b>\n📅 {d} · {c}",
        "al_today": "🔥 <b>Releasing on OTT today</b>",
        "al_rel": "✅ <b>Released on OTT</b> ({d})\n📺 Platform not listed yet",
        "al_changed": "📅 <b>Date changed</b>\n",
        "al_removed": "🗑 <i>Removed from your watchlist.</i>",
        "rg_title": "📅 <b>{n} OTT this week</b>",
        "rg_checking": "🔎 <i>Checking {n} releases…</i>",
        "gs_title": "⚙️ <b>Group settings</b>\n\n🌐 Language: <b>{l}</b>\n🗑 Auto delete: <b>{d}</b>\n📡 Bot: <b>{s}</b>\n\n<i>Group admins can change these.</i>",
        "gs_lang_btn": "🌐 Language: {l}",
        "gs_del_btn": "🗑 Delete: {d}",
        "gs_on_btn": "📡 Bot: {s}",
        "gs_admin_only": "🔒 Group admins only",
        "gs_off": "off",
        "gs_secs": "{n}s",
        "gs_on": "ON ✅",
        "gs_disabled": "OFF ⛔",
        "gs_pm": "⚙️ Use /settings inside your group (group admins only).",
        "in_open": "Open OTT Radar",
        "in_none": "😕 Not found. Open OTT Radar",
        "in_live": "✅ Streaming: {x}",
        "in_date": "⏳ OTT: {d}",
        "in_rel": "✅ OTT release: {d}",
        "in_none_ott": "❓ No OTT info yet",
    },
    "ml": {
        "streaming": "✅ <b>ഇപ്പോൾ സ്ട്രീമിംഗ് ചെയ്യുന്നു</b>",
        "today_ott": "🔥 <b>ഇന്ന് OTT-യിൽ റിലീസ്</b>",
        "soon": "⏳ <b>ഉടൻ OTT-യിൽ വരുന്നു</b>",
        "plat_na": "📺 പ്ലാറ്റ്ഫോം: <i>ഇതുവരെ പ്രഖ്യാപിച്ചിട്ടില്ല</i>",
        "plat_unlisted": "📺 പ്ലാറ്റ്ഫോം: <i>ഇതുവരെ ലിസ്റ്റ് ചെയ്തിട്ടില്ല</i>",
        "rent": "🛒 <b>വാടകയ്ക്ക് / വാങ്ങാൻ മാത്രം</b>",
        "released_ott": "✅ <b>OTT-യിൽ റിലീസ് ചെയ്തു</b> ({d})",
        "in_theatre": "🎥 <b>തിയേറ്ററുകളിൽ ഓടുന്നു</b>",
        "no_ott_date": "🚫 <i>OTT തീയതി ഇതുവരെ ഇല്ല</i>",
        "not_released": "🎬 <b>ഇതുവരെ റിലീസ് ആയിട്ടില്ല</b>",
        "theatre_rel": "🎟 തിയേറ്റർ റിലീസ്: {d}",
        "no_info": "❓ <b>OTT വിവരം ഇതുവരെ ഇല്ല</b>",
        "no_info2": "<i>ഇന്ത്യയിൽ റിലീസ് ചെയ്തിട്ടുണ്ടാകില്ല</i>",
        "premieres": "⏳ <b>പ്രീമിയർ: {d}</b> · {c}",
        "premieres_today": "🔥 <b>ഇന്ന് പ്രീമിയർ</b>",
        "not_on_ott": "📡 <b>ഇന്ത്യയിൽ OTT-യിൽ ഇല്ല (ഇതുവരെ)</b>",
        "aired_on": "📺 സംപ്രേഷണം: {x}",
        "latest": "🆕 ഏറ്റവും പുതിയത്: S{s}E{e} · {d}",
        "next": "⏭ അടുത്തത്: S{s}E{e} · {d} ({c})",
        "ended": "🏁 അവസാനിച്ചു",
        "canceled": "🏁 നിർത്തലാക്കി",
        "series_tag": "സീരീസ്",
        "seasons": "📚 {n} സീസൺ",
        "eps": " · {n} എപ്പിസോഡ്",
        "trailer": "▶️ ട്രെയിലർ",
        "watch": "📺 എവിടെ കാണാം",
        "notify_btn": "🔔 OTT-യിൽ വരുമ്പോൾ അറിയിക്കൂ",
        "cd_today": "🔥 ഇന്ന്",
        "cd_tom": "🔥 നാളെ",
        "cd_days": "{n} ദിവസത്തിനുള്ളിൽ",
        "searching": "🔎 <i>തിരയുന്നു…</i>",
        "not_found": "😕 <b>{q}</b> എന്ന സിനിമയോ സീരീസോ കണ്ടെത്തിയില്ല\n<i>അക്ഷരത്തെറ്റ് നോക്കി വീണ്ടും ശ്രമിക്കൂ.</i>",
        "matches": "🤔 <i>{q}</i> — <b>{n} ഫലങ്ങൾ</b>\n<i>വേണ്ടത് തിരഞ്ഞെടുക്കൂ 👇</i>",
        "fuzzy": "🔍 <i>{q}</i> കൃത്യമായി കണ്ടെത്തിയില്ല\n<b>ഇതാണോ ഉദ്ദേശിച്ചത്?</b> 👇",
        "fuzzy_grp": "🔍 <i>{q}</i> കൃത്യമായി കണ്ടെത്തിയില്ല\n<b>ഇതാണോ ഉദ്ദേശിച്ചത്:</b>\n{lines}\n\n<i>ശരിയായ പേരിൽ വീണ്ടും ശ്രമിക്കൂ.</i>",
        "other_matches": "\n\n🔀 <b>മറ്റ് ഫലങ്ങൾ</b>\n{lines}",
        "pick_pm": "\n👉 കൃത്യമായത് PM-ൽ തിരഞ്ഞെടുക്കൂ: t.me/{u}",
        "up_title": "📅 <b>ഈ ആഴ്ച OTT-യിൽ</b>",
        "sec_movies": "🎬 <b>സിനിമകൾ</b>",
        "sec_series": "📺 <b>സീരീസുകൾ</b>",
        "sec_ml": "🌴 <b>മലയാളം</b>",
        "up_empty": "😕 <i>ഇതുവരെ ഒന്നും ലിസ്റ്റ് ചെയ്തിട്ടില്ല. TMDB-ൽ OTT തീയതി വൈകിയാണ് വരുന്നത്, പിന്നീട് നോക്കൂ.</i>",
        "up_checking": "🔎 <i>ഈ ആഴ്ച നോക്കുന്നു…</i>",
        "btn_up": "📅 ഈ ആഴ്ച OTT-യിൽ",
        "btn_back": "⬅️ തിരികെ",
        "btn_back_genres": "⬅️ വിഭാഗങ്ങളിലേക്ക്",
        "btn_lang": "🌐 ഭാഷ",
        "genre_head": "{e} <b>{g}</b> — ഇപ്പോൾ OTT-യിൽ\n",
        "tap": "<i>സിനിമ തിരഞ്ഞെടുക്കൂ 👇</i>",
        "nothing": "😕 <i>ഒന്നും കണ്ടെത്തിയില്ല.</i>",
        "loading": "⏳ ലോഡ് ചെയ്യുന്നു…",
        "could_not": "😕 ലോഡ് ചെയ്യാനായില്ല. വീണ്ടും ശ്രമിക്കൂ.",
        "lang_pick": "🌐 <b>Choose language</b>\nഭാഷ തിരഞ്ഞെടുക്കൂ",
        "lang_set": "✅ മലയാളം",
        "admin_extra": "🔔 <b>/notify പേര്</b> — OTT അലേർട്ട് PM-ൽ <i>(അഡ്മിൻ)</i>\n",
        "welcome": "👋 നമസ്കാരം <b>{name}</b>!\n\n📡 <b>OTT Radar</b>\n<i>ഏത് സിനിമയും സീരീസും ഇന്ത്യയിൽ എവിടെ സ്ട്രീം ചെയ്യുന്നു എന്ന് കണ്ടെത്താം.</i>\n\n🎬 സിനിമ / സീരീസിന്റെ <b>പേര്</b> ടൈപ്പ് ചെയ്യൂ\n📅 പുതിയ റിലീസുകൾക്ക് <b>ഈ ആഴ്ച OTT-യിൽ</b> അമർത്തൂ\n🎭 അല്ലെങ്കിൽ <b>വിഭാഗം</b> തിരഞ്ഞെടുക്കൂ 👇\n{extra}\n<i>Made with 💙 by Goutham Josh</i>",
        "grp_help": "📡 <b>OTT Radar</b>\n\n🎬 <code>/ott പേര്</code> — സിനിമ/സീരീസ് OTT സ്റ്റാറ്റസ്\n📅 <code>/upcoming</code> — ഈ ആഴ്ചത്തെ OTT റിലീസുകൾ\n🌴 <code>/malayalam</code> · 🪔 <code>/tamil</code> — ഭാഷ അനുസരിച്ച് ഈ ആഴ്ച\n🎭 <code>/genre action</code> — വിഭാഗം അനുസരിച്ച്\n⚙️ <code>/settings</code> — ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് മാത്രം\n\n<i>ബട്ടണുകൾക്കും എളുപ്പ തിരച്ചിലിനും എന്റെ PM തുറക്കൂ 👇</i>",
        "ott_usage": "ℹ️ ഉപയോഗം: <code>/ott സിനിമയുടെ പേര്</code>",
        "genres_head": "🎭 <b>വിഭാഗങ്ങൾ</b>\n",
        "genres_use": "\n\nഉപയോഗം: <code>/genre action</code>",
        "feed_head": "🆕 <b>ഇന്ന് OTT-യിൽ പുതുതായി</b>",
        "feed_bot": "\n\n🤖 ഏത് ടൈറ്റിലും പരിശോധിക്കൂ: t.me/{u}",
        "al_head": "🔔 <b>OTT അലേർട്ട്</b>",
        "al_live": "✅ <b>ഇപ്പോൾ സ്ട്രീമിംഗ്</b>: {x}",
        "al_date": "⏳ <b>OTT തീയതി പ്രഖ്യാപിച്ചു</b>\n📅 {d} · {c}",
        "al_today": "🔥 <b>ഇന്ന് OTT-യിൽ റിലീസ്</b>",
        "al_rel": "✅ <b>OTT-യിൽ റിലീസ് ചെയ്തു</b> ({d})\n📺 പ്ലാറ്റ്ഫോം ലിസ്റ്റ് ചെയ്തിട്ടില്ല",
        "al_changed": "📅 <b>തീയതി മാറി</b>\n",
        "al_removed": "🗑 <i>വാച്ച്‌ലിസ്റ്റിൽ നിന്ന് നീക്കി.</i>",
        "rg_title": "📅 <b>ഈ ആഴ്ച {n} OTT</b>",
        "rg_checking": "🔎 <i>{n} റിലീസുകൾ നോക്കുന്നു…</i>",
        "gs_title": "⚙️ <b>ഗ്രൂപ്പ് സെറ്റിംഗ്സ്</b>\n\n🌐 ഭാഷ: <b>{l}</b>\n🗑 ഓട്ടോ ഡിലീറ്റ്: <b>{d}</b>\n📡 ബോട്ട്: <b>{s}</b>\n\n<i>ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് ഇത് മാറ്റാം.</i>",
        "gs_lang_btn": "🌐 ഭാഷ: {l}",
        "gs_del_btn": "🗑 ഡിലീറ്റ്: {d}",
        "gs_on_btn": "📡 ബോട്ട്: {s}",
        "gs_admin_only": "🔒 ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് മാത്രം",
        "gs_off": "ഓഫ്",
        "gs_secs": "{n} സെക്കൻഡ്",
        "gs_on": "ഓൺ ✅",
        "gs_disabled": "ഓഫ് ⛔",
        "gs_pm": "⚙️ നിങ്ങളുടെ ഗ്രൂപ്പിൽ /settings ഉപയോഗിക്കൂ (ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് മാത്രം).",
        "in_open": "OTT Radar തുറക്കൂ",
        "in_none": "😕 കണ്ടെത്തിയില്ല. OTT Radar തുറക്കൂ",
        "in_live": "✅ സ്ട്രീമിംഗ്: {x}",
        "in_date": "⏳ OTT: {d}",
        "in_rel": "✅ OTT റിലീസ്: {d}",
        "in_none_ott": "❓ OTT വിവരം ഇതുവരെ ഇല്ല",
    },
}


def tx(lang, key, **kw):
    s = T.get(lang, T["en"]).get(key) or T["en"][key]
    return s.format(**kw) if kw else s


PREFS = {}  # str(uid) -> "en" | "ml"


# ---------- storage: MongoDB if MONGO_URI set, else JSON files ----------
DB = None  # motor database, or None -> JSON files
_alert_last = {}


async def alert(key, text):
    """PM admins about a problem. Same key at most once per hour."""
    now = time.time()
    if now - _alert_last.get(key, 0) < ALERT_COOLDOWN:
        return
    _alert_last[key] = now
    print("ALERT:", key, text)
    for uid in ADMINS:
        try:
            await app.send_message(uid, f"⚠️ <b>OTT Radar alert</b>\n{text}")
        except Exception:
            pass  # admin never pressed /start in bot PM


def short_err(e):
    return esc(str(e)[:250])


META = {}  # {"last_feed": "YYYY-MM-DD"}
GROUPS = {}  # str(chat_id) -> {"lang": "en|ml", "delete": secs, "on": bool}


def gcfg(chat_id):
    """settings of one group, with defaults"""
    c = GROUPS.get(str(chat_id), {})
    return {
        "lang": c.get("lang", GROUP_LANG),
        "delete": c.get("delete", DELETE_AFTER),
        "on": c.get("on", True),
    }


async def db_init():
    global DB
    if not MONGO_URI:
        print("Storage: JSON files (set MONGO_URI for MongoDB)")
        return
    try:
        from motor.motor_asyncio import AsyncIOMotorClient

        cli = AsyncIOMotorClient(MONGO_URI, serverSelectionTimeoutMS=8000)
        await cli.admin.command("ping")
        DB = cli[MONGO_DB]
        print(f"Storage: MongoDB connected (db={MONGO_DB})")
    except Exception as e:
        DB = None
        print("MongoDB failed, using JSON files:", e)
        await alert("db_init", f"MongoDB failed at start. Using files (lost on redeploy).\n<code>{short_err(e)}</code>")


def file_load(path, target):
    try:
        with open(path, encoding="utf-8") as f:
            target.update(json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"Load error {path}:", e)


def file_save(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception as e:
        print(f"Save error {path}:", e)


async def load_prefs():
    if DB is not None:
        try:
            async for doc in DB["prefs"].find():
                PREFS[doc["_id"]] = doc.get("lang", "en")
            return
        except Exception as e:
            print("Mongo prefs load error:", e)
            await alert("db_prefs_load", f"Mongo prefs load error:\n<code>{short_err(e)}</code>")
    file_load(PREFS_FILE, PREFS)


def get_lang(uid):
    return PREFS.get(str(uid), "en")


async def set_lang(uid, lang):
    PREFS[str(uid)] = lang
    if DB is not None:
        try:
            await DB["prefs"].update_one(
                {"_id": str(uid)}, {"$set": {"lang": lang}}, upsert=True
            )
            return
        except Exception as e:
            print("Mongo prefs save error:", e)
            await alert("db_prefs_save", f"Mongo prefs save error:\n<code>{short_err(e)}</code>")
    file_save(PREFS_FILE, PREFS)


async def load_meta():
    if DB is not None:
        try:
            doc = await DB["meta"].find_one({"_id": "main"})
            if doc:
                doc.pop("_id", None)
                META.update(doc)
            return
        except Exception as e:
            print("Mongo meta load error:", e)
            await alert("db_meta", f"Mongo meta error:\n<code>{short_err(e)}</code>")
    file_load(META_FILE, META)


async def save_meta():
    if DB is not None:
        try:
            await DB["meta"].replace_one({"_id": "main"}, dict(META), upsert=True)
            return
        except Exception as e:
            print("Mongo meta save error:", e)
            await alert("db_meta", f"Mongo meta error:\n<code>{short_err(e)}</code>")
    file_save(META_FILE, META)


async def load_groups():
    if DB is not None:
        try:
            async for doc in DB["groups"].find():
                GROUPS[doc.pop("_id")] = doc
            return
        except Exception as e:
            print("Mongo groups load error:", e)
            await alert("db_groups", f"Mongo groups error:\n<code>{short_err(e)}</code>")
    file_load(GROUPS_FILE, GROUPS)


async def save_group(chat_id):
    key = str(chat_id)
    if DB is not None:
        try:
            await DB["groups"].replace_one({"_id": key}, dict(GROUPS[key]), upsert=True)
            return
        except Exception as e:
            print("Mongo groups save error:", e)
            await alert("db_groups", f"Mongo groups error:\n<code>{short_err(e)}</code>")
    file_save(GROUPS_FILE, GROUPS)


def lang_name(code, lang="en"):
    if lang == "ml" and code in LANGS_ML:
        return LANGS_ML[code]
    return LANGS.get(code, (code or "").upper())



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


def countdown(iso, lang="en"):
    try:
        n = (datetime.date.fromisoformat(iso) - today_ist()).days
    except Exception:
        return ""
    if n == 0:
        return tx(lang, "cd_today")
    if n == 1:
        return tx(lang, "cd_tom")
    return tx(lang, "cd_days", n=n)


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
    except Exception as e:
        asyncio.create_task(alert("tmdb_net", f"TMDB request failed:\n<code>{short_err(e)}</code>"))
        return {}
    if r.status_code == 200:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (time.time(), data)
    elif r.status_code in (401, 403):
        asyncio.create_task(alert("tmdb_key", "TMDB rejected the API key. Check <code>TMDB_KEY</code>."))
    elif r.status_code == 429:
        asyncio.create_task(alert("tmdb_rate", "TMDB rate limit hit (429). Slow down or wait."))
    return data


async def ensure_genres(lang="en"):
    g = GENRES.setdefault(lang, {})
    if not g:
        extra = {"language": "ml-IN"} if lang == "ml" else {}
        data = await tmdb("/genre/movie/list", **extra)
        for x in data.get("genres", []):
            g[x["id"]] = x["name"]
    return g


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


def opt_label(it, lang="en"):
    y = it["date"][:4] or "????"
    name = lang_name(it["lang"], lang)
    icon = "🎬" if it["kind"] == "movie" else "📺"
    return f"{icon} {it['title']} ({y})" + (f" · {name}" if name else "")


def cbdata(it):
    return f"{'m' if it['kind'] == 'movie' else 't'}:{it['id']}"


def choice_markup(items, prefix="", lang="en"):
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=prefix + cbdata(it))]
            for it in items
        ]
    )


# ---------- search + spell check ----------
def norm(x):
    # keep latin, digits and Indic scripts (Malayalam, Tamil, Hindi...)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ऀ-෿]+", " ", (x or "").lower())).strip()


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
            best = max(
                best,
                difflib.SequenceMatcher(None, nq, nt).ratio(),
                # ignore spaces: "moneyheist" == "money heist"
                difflib.SequenceMatcher(None, nq.replace(" ", ""), nt.replace(" ", "")).ratio(),
            )
    return best


async def _search(kind, q, year=None, page=1, ml=False):
    p = {"query": q, "page": page}
    if ml:
        p["language"] = "ml-IN"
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
    has_ml = bool(re.search(r"[\u0d00-\u0d7f]", q))  # typed in Malayalam script

    found = {}
    jobs = [_search(k, q, year, p, has_ml) for k in ("movie", "tv") for p in (1, 2)]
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
        jobs = [_search(k, v, ml=has_ml) for v in variants for k in ("movie", "tv")]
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
async def get_detail(kind, mid, lang="en"):
    extra = "videos,watch/providers" + (",release_dates" if kind == "movie" else "")
    p = {"append_to_response": extra}
    if lang == "ml":
        p["language"] = "ml-IN"
        p["include_video_language"] = "ml,en,ta,hi,null"
    d = await tmdb(f"/{kind}/{mid}", **p)
    if lang == "ml" and d and not d.get("overview"):
        # no Malayalam synopsis on TMDB: fall back to English
        d["overview"] = (await tmdb(f"/{kind}/{mid}")).get("overview", "")
    return d


def clean_providers(lst):
    seen, out = set(), []
    for p in lst:
        n = p["provider_name"].replace(" with Ads", "").strip()
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def movie_status(d, wp, lang="en"):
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
        return tx(lang, "streaming") + "\n📺 " + " • ".join(esc(x) for x in flat)
    if future_dig:
        head = tx(lang, "today_ott") if future_dig[0] == today else tx(lang, "soon")
        return (
            f"{head}\n"
            f"📅 {fmt_date(future_dig[0])} · {countdown(future_dig[0], lang)}\n"
            + tx(lang, "plat_na")
        )
    if rent:
        return tx(lang, "rent") + "\n📺 " + " • ".join(esc(x) for x in rent)
    if past_dig:
        return (
            tx(lang, "released_ott", d=fmt_date(past_dig[-1])) + "\n" + tx(lang, "plat_unlisted")
        )
    if theatre:
        first = min(theatre)
        if first <= today:
            return tx(lang, "in_theatre") + "\n" + tx(lang, "no_ott_date")
        return tx(lang, "not_released") + "\n" + tx(lang, "theatre_rel", d=fmt_date(first))
    return tx(lang, "no_info") + "\n" + tx(lang, "no_info2")


def tv_status(d, wp, lang="en"):
    flat = clean_providers(wp.get("flatrate", []))
    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))
    today = today_ist().isoformat()
    first = d.get("first_air_date") or ""
    nxt = d.get("next_episode_to_air") or {}
    last = d.get("last_episode_to_air") or {}
    lines = []

    if flat:
        lines.append(tx(lang, "streaming") + "\n📺 " + " • ".join(esc(x) for x in flat))
    elif first and first > today:
        lines.append(
            tx(lang, "premieres", d=fmt_date(first), c=countdown(first, lang))
            + "\n"
            + tx(lang, "plat_na")
        )
    elif first == today:
        lines.append(tx(lang, "premieres_today") + "\n" + tx(lang, "plat_unlisted"))
    elif rent:
        lines.append(tx(lang, "rent") + "\n📺 " + " • ".join(esc(x) for x in rent))
    else:
        nets = [n["name"] for n in d.get("networks", [])][:3]
        s = tx(lang, "not_on_ott")
        if nets:
            s += "\n" + tx(lang, "aired_on", x=" • ".join(esc(n) for n in nets))
        lines.append(s)

    if last.get("air_date") and last["air_date"] <= today:
        lines.append(
            tx(
                lang, "latest",
                s=last.get("season_number", "?"), e=last.get("episode_number", "?"),
                d=fmt_date(last["air_date"]),
            )
        )
    if nxt.get("air_date"):
        lines.append(
            tx(
                lang, "next",
                s=nxt.get("season_number", "?"), e=nxt.get("episode_number", "?"),
                d=fmt_date(nxt["air_date"]), c=countdown(nxt["air_date"], lang),
            )
        )
    elif d.get("status") == "Ended":
        lines.append(tx(lang, "ended"))
    elif d.get("status") == "Canceled":
        lines.append(tx(lang, "canceled"))
    return "\n".join(lines)


def build_card(d, kind="movie", lang="en"):
    """returns (caption_html, poster_url, button_rows)"""
    is_tv = kind == "tv"
    title = esc(d.get("name") if is_tv else d.get("title"))
    date = d.get("first_air_date") if is_tv else d.get("release_date")
    year = (date or "")[:4]
    head = (
        f"{'📺' if is_tv else '🎬'} <b>{title}</b>"
        + (f" ({year})" if year else "")
        + (f" · <i>{tx(lang, 'series_tag')}</i>" if is_tv else "")
    )

    meta = []
    if d.get("vote_count"):
        meta.append(f"⭐ {d['vote_average']:.1f}/10")
    if is_tv:
        ns, ne = d.get("number_of_seasons"), d.get("number_of_episodes")
        if ns:
            meta.append(
                tx(lang, "seasons", n=ns, s="s" if ns != 1 else "")
                + (tx(lang, "eps", n=ne) if ne else "")
            )
    elif d.get("runtime"):
        h, m = divmod(d["runtime"], 60)
        meta.append(f"⏱ {h}h {m}m" if h else f"⏱ {m}m")
    meta_line = " • ".join(meta)

    genres = " • ".join(esc(g["name"]) for g in d.get("genres", []))
    genre_line = f"🎭 {genres}" if genres else ""

    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    status = tv_status(d, wp, lang) if is_tv else movie_status(d, wp, lang)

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
        row.append(InlineKeyboardButton(tx(lang, "trailer"), url=f"https://youtu.be/{yt}"))
    if wp.get("link"):
        row.append(InlineKeyboardButton(tx(lang, "watch"), url=wp["link"]))
    return caption, poster, ([row] if row else [])


async def card_parts(kind, mid, buttons=True, note="", prefix="", notify_btn=False, lang="en"):
    d = await get_detail(kind, mid, lang)
    if not (d.get("title") or d.get("name")):
        return None
    caption, poster, rows = build_card(d, kind, lang)
    if notify_btn:
        rows = rows + [
            [InlineKeyboardButton(tx(lang, "notify_btn"), callback_data=f"n{kind[0]}:{mid}")]
        ]
    markup = InlineKeyboardMarkup(rows) if (buttons and rows) else None
    return prefix + caption + note, poster, markup


async def send_card(msg, kind, mid, buttons, note="", notify_btn=False, lang="en"):
    parts = await card_parts(kind, mid, buttons, note, notify_btn=notify_btn, lang=lang)
    if not parts:
        return [await msg.reply_text(tx(lang, "could_not"))]
    caption, poster, markup = parts
    if poster:
        try:
            return [await msg.reply_photo(poster, caption=caption, reply_markup=markup)]
        except Exception:
            pass
    return [
        await msg.reply_text(caption, reply_markup=markup, disable_web_page_preview=True)
    ]


async def push(chat, caption, poster, markup):
    """send card to any chat (channel / admin PM)"""
    if poster and len(caption) <= 1024:
        try:
            return await app.send_photo(chat, poster, caption=caption, reply_markup=markup)
        except Exception:
            pass
    return await app.send_message(
        chat, caption, reply_markup=markup, disable_web_page_preview=True
    )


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


async def discover(gid, lang="en"):
    today = today_ist()
    base = {
        "region": "IN",
        "with_genres": gid,
        "with_release_type": 4,
        "sort_by": "popularity.desc",
        "release_date.gte": (today - datetime.timedelta(days=30)).isoformat(),
        "release_date.lte": (today + datetime.timedelta(days=30)).isoformat(),
    }
    jobs = [tmdb("/discover/movie", **base)]
    if lang == "ml":  # Malayalam films first
        jobs.insert(0, tmdb("/discover/movie", with_original_language="ml", **base))
    items, seen = [], set()
    for res in await asyncio.gather(*jobs):
        for m in res.get("results", []):
            if m["id"] not in seen:
                seen.add(m["id"])
                items.append(mk(m, "movie"))
    return items[:10]


async def window_data(lo, hi, n_movies=15, n_shows=10, ml=False):
    """movies with India OTT date in [lo, hi] + series premiering on streaming"""
    mbase = {
        "region": "IN",
        "with_release_type": 4,
        "sort_by": "popularity.desc",
        "release_date.gte": lo,
        "release_date.lte": hi,
    }
    jobs = [
        tmdb("/discover/movie", **mbase),
        tmdb(
            "/discover/tv",
            watch_region="IN",
            with_watch_monetization_types="flatrate",
            sort_by="popularity.desc",
            **{"first_air_date.gte": lo, "first_air_date.lte": hi},
        ),
    ]
    if ml:  # make sure Malayalam films show up even if less popular
        jobs.append(tmdb("/discover/movie", with_original_language="ml", **mbase))
    res = await asyncio.gather(*jobs)

    movies, seen = [], set()
    lists = [res[0].get("results", [])[:n_movies]]
    if ml:
        lists.append(res[2].get("results", [])[:10])
    for lst in lists:
        for m in lst:
            if m["id"] not in seen:
                seen.add(m["id"])
                movies.append(mk(m, "movie"))
    await enrich_digital(movies, lo, hi)
    movies = sorted((m for m in movies if m.get("ott")), key=lambda x: x["ott"])
    shows = [mk(m, "tv") for m in res[1].get("results", [])[:n_shows]]
    shows = sorted((s for s in shows if s["date"]), key=lambda x: x["date"])
    return movies, shows


async def upcoming_data(days=7, lang="en"):
    d0 = today_ist()
    return await window_data(
        d0.isoformat(), (d0 + datetime.timedelta(days=days)).isoformat(), ml=(lang == "ml")
    )


def order_items(movies, shows, lang="en"):
    """display order: Malayalam films first in ml mode"""
    if lang == "ml":
        movies = [m for m in movies if m["lang"] == "ml"] + [
            m for m in movies if m["lang"] != "ml"
        ]
    return movies + shows


def upcoming_text(movies, shows, days=7, lang="en"):
    d0 = today_ist()
    e = d0 + datetime.timedelta(days=days)
    out = [tx(lang, "up_title"), f"<i>{d0:%d %b} – {e:%d %b}</i>"]

    def line(it, d):
        name = lang_name(it["lang"], lang)
        return (
            f"• <code>{short_date(d)}</code> {esc(it['title'])}"
            + (f" <i>({name})</i>" if name else "")
        )

    if lang == "ml":
        ml_movies = [m for m in movies if m["lang"] == "ml"]
        movies = [m for m in movies if m["lang"] != "ml"]
        if ml_movies:
            out += ["", tx(lang, "sec_ml")] + [line(m, m["ott"]) for m in ml_movies]
    if movies:
        out += ["", tx(lang, "sec_movies")] + [line(m, m["ott"]) for m in movies]
    if shows:
        out += ["", tx(lang, "sec_series")] + [line(s, s["date"]) for s in shows]
    if not out[2:]:
        out += ["", tx(lang, "up_empty")]
    return "\n".join(out)


# ---------- misc UI ----------
async def auto_delete(*msgs):
    if not msgs:
        return
    delay = DELETE_AFTER
    try:
        delay = gcfg(msgs[0].chat.id)["delete"]  # per-group setting
    except Exception:
        pass
    if not delay:
        return  # auto delete off for this group
    await asyncio.sleep(delay)
    for m in msgs:
        try:
            await m.delete()
        except Exception:
            pass


def welcome_text(name, admin=False, lang="en"):
    return tx(
        lang, "welcome", name=esc(name), extra=tx(lang, "admin_extra") if admin else ""
    )


async def genre_keyboard(lang="en"):
    genres = await ensure_genres(lang)
    btns = [
        InlineKeyboardButton(f"{GENRE_EMOJI.get(gid, '🎞')} {name}", callback_data=f"g:{gid}")
        for gid, name in genres.items()
    ]
    rows = [
        [InlineKeyboardButton(tx(lang, "btn_up"), callback_data="up")],
        [
            InlineKeyboardButton(f"{emo} {lang_name(code, lang)}", callback_data=f"rg:{code}")
            for code, emo in REGIONAL.items()
        ],
    ]
    rows += [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([InlineKeyboardButton(tx(lang, "btn_lang"), callback_data="lang")])
    return InlineKeyboardMarkup(rows)


def lang_markup():
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🇬🇧 English", callback_data="l:en"),
                InlineKeyboardButton("🌴 മലയാളം", callback_data="l:ml"),
            ]
        ]
    )


# ---------- PM ----------
@app.on_message(filters.private & filters.command(MENU_CMDS))
async def pm_menu(_, msg):
    u = msg.from_user
    lang = get_lang(u.id) if u else "en"
    await msg.reply_text(
        welcome_text(u.first_name if u else "there", bool(u and is_admin(u.id)), lang),
        reply_markup=await genre_keyboard(lang),
    )


@app.on_message(filters.private & filters.command("lang"))
async def lang_cmd(_, msg):
    await msg.reply_text(tx("en", "lang_pick"), reply_markup=lang_markup())


@app.on_message(filters.private & filters.text & ~filters.command(ALL_CMDS))
async def pm_name(_, msg):
    uid = msg.from_user.id if msg.from_user else 0
    lang = get_lang(uid)
    text = re.sub(r"^/ott(@\w+)?\s*", "", msg.text.strip())
    status = await msg.reply_text(tx(lang, "searching"))
    kind, items = await find_titles(text)
    if kind == "none":
        return await status.edit_text(tx(lang, "not_found", q=esc(text)))
    if kind == "one":
        await send_card(
            msg, items[0]["kind"], items[0]["id"], buttons=True,
            notify_btn=is_admin(uid), lang=lang,
        )
        return await status.delete()
    if kind == "many":
        head = tx(lang, "matches", n=len(items), q=esc(text))
    else:
        head = tx(lang, "fuzzy", q=esc(text))
    await status.edit_text(head, reply_markup=choice_markup(items, lang=lang))


@app.on_callback_query()
async def cb(_, q):
    data = q.data
    if data.startswith("gs:"):  # group settings (group admins)
        return await group_settings_cb(q)
    # other buttons only work in PM
    if q.message.chat.type != ChatType.PRIVATE:
        return await q.answer()
    uid = q.from_user.id
    lang = get_lang(uid)

    # --- admin only: notify / watchlist ---
    if data[:3] in ("nm:", "nt:"):
        if not is_admin(uid):
            return await q.answer("🔒 Admin only", show_alert=True)
        kind = "movie" if data[1] == "m" else "tv"
        return await q.answer(await add_watch(uid, kind, int(data[3:])), show_alert=True)

    if data.startswith("rm:"):
        if not is_admin(uid):
            return await q.answer("🔒 Admin only", show_alert=True)
        _, c, mid = data.split(":")
        wkey = f"{uid}:{'movie' if c == 'm' else 'tv'}:{mid}"
        WATCH.pop(wkey, None)
        await save_watch(wkey)
        await q.answer("🗑 Removed")
        text, markup = watch_view(uid)
        return await q.message.edit_text(text, reply_markup=markup)

    # --- language ---
    if data == "lang":
        await q.answer()
        return await q.message.edit_text(tx("en", "lang_pick"), reply_markup=lang_markup())

    if data.startswith("l:"):
        new = "ml" if data == "l:ml" else "en"
        await set_lang(uid, new)
        await q.answer(tx(new, "lang_set"))
        return await q.message.edit_text(
            welcome_text(q.from_user.first_name, is_admin(uid), new),
            reply_markup=await genre_keyboard(new),
        )

    await q.answer(tx(lang, "loading") if data[:2] in ("m:", "t:") else None)

    if data == "back":
        await q.message.edit_text(
            welcome_text(q.from_user.first_name, is_admin(uid), lang),
            reply_markup=await genre_keyboard(lang),
        )

    elif data == "up":
        movies, shows = await upcoming_data(lang=lang)
        rows = [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in order_items(movies, shows, lang)[:10]
        ]
        rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
        await q.message.edit_text(
            upcoming_text(movies, shows, lang=lang), reply_markup=InlineKeyboardMarkup(rows)
        )

    elif data.startswith("rg:"):
        code = data[3:]
        movies, shows = await regional_data(code)
        rows = [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in (movies + shows)[:10]
        ]
        rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
        await q.message.edit_text(
            regional_text(movies, shows, code, lang), reply_markup=InlineKeyboardMarkup(rows)
        )

    elif data.startswith("g:"):
        genres = await ensure_genres(lang)
        gid = int(data[2:])
        movies = await discover(gid, lang)
        rows = [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in movies
        ]
        rows.append([InlineKeyboardButton(tx(lang, "btn_back_genres"), callback_data="back")])
        text = tx(lang, "genre_head", e=GENRE_EMOJI.get(gid, "🎞"), g=esc(genres.get(gid, ""))) + (
            tx(lang, "tap") if movies else tx(lang, "nothing")
        )
        await q.message.edit_text(text, reply_markup=InlineKeyboardMarkup(rows))

    elif data[:2] in ("m:", "t:"):
        kind = "movie" if data[0] == "m" else "tv"
        await send_card(
            q.message, kind, int(data[2:]), buttons=True, notify_btn=is_admin(uid), lang=lang
        )


# ---------- /upcoming (PM + group) ----------
@app.on_message(filters.command("upcoming"))
async def upcoming_cmd(_, msg):
    private = is_private(msg)
    if private:
        lang = get_lang(msg.from_user.id) if msg.from_user else "en"
    else:
        cfg = gcfg(msg.chat.id)
        if not cfg["on"]:
            return
        lang = cfg["lang"]
    status = await msg.reply_text(tx(lang, "up_checking"))
    movies, shows = await upcoming_data(lang=lang)
    text = upcoming_text(movies, shows, lang=lang)
    if private:
        rows = [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in order_items(movies, shows, lang)[:10]
        ]
        await status.edit_text(
            text, reply_markup=InlineKeyboardMarkup(rows) if rows else None
        )
    else:
        await status.edit_text(text)
        asyncio.create_task(auto_delete(status, msg))


# ---------- Malayalam / Tamil "this week" ----------
async def regional_data(code, days=7):
    """OTT releases this week, only films/series whose original language is `code`"""
    d0 = today_ist()
    lo, hi = d0.isoformat(), (d0 + datetime.timedelta(days=days)).isoformat()
    mv, tv = await asyncio.gather(
        tmdb(
            "/discover/movie",
            region="IN",
            with_release_type=4,
            with_original_language=code,
            sort_by="popularity.desc",
            **{"release_date.gte": lo, "release_date.lte": hi},
        ),
        tmdb(
            "/discover/tv",
            watch_region="IN",
            with_watch_monetization_types="flatrate",
            with_original_language=code,
            sort_by="popularity.desc",
            **{"first_air_date.gte": lo, "first_air_date.lte": hi},
        ),
    )
    movies = [mk(m, "movie") for m in mv.get("results", [])[:15]]
    await enrich_digital(movies, lo, hi)
    movies = sorted((m for m in movies if m.get("ott")), key=lambda x: x["ott"])
    shows = [mk(m, "tv") for m in tv.get("results", [])[:10]]
    shows = sorted((x for x in shows if x["date"]), key=lambda x: x["date"])
    return movies, shows


def regional_text(movies, shows, code, lang="en"):
    d0 = today_ist()
    e = d0 + datetime.timedelta(days=7)
    out = [tx(lang, "rg_title", n=lang_name(code, lang)), f"<i>{d0:%d %b} – {e:%d %b}</i>"]

    def line(it, d):
        return f"• <code>{short_date(d)}</code> {esc(it['title'])}"

    if movies:
        out += ["", tx(lang, "sec_movies")] + [line(m, m["ott"]) for m in movies]
    if shows:
        out += ["", tx(lang, "sec_series")] + [line(x, x["date"]) for x in shows]
    if not movies and not shows:
        out += ["", tx(lang, "up_empty")]
    return "\n".join(out)


@app.on_message(filters.command(["malayalam", "tamil"]))
async def regional_cmd(_, msg):
    code = "ml" if msg.command[0].lower().startswith("mal") else "ta"
    private = is_private(msg)
    if private:
        lang = get_lang(msg.from_user.id) if msg.from_user else "en"
    else:
        cfg = gcfg(msg.chat.id)
        if not cfg["on"]:
            return
        lang = cfg["lang"]
    status = await msg.reply_text(tx(lang, "rg_checking", n=lang_name(code, lang)))
    movies, shows = await regional_data(code)
    text = regional_text(movies, shows, code, lang)
    if private:
        rows = [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in (movies + shows)[:10]
        ]
        await status.edit_text(
            text, reply_markup=InlineKeyboardMarkup(rows) if rows else None
        )
    else:
        await status.edit_text(text)
        asyncio.create_task(auto_delete(status, msg))


# ---------- per-group settings ----------
async def is_group_admin(chat_id, user):
    if not user:
        return False
    if is_admin(user.id):  # bot admins can manage any group
        return True
    try:
        m = await app.get_chat_member(chat_id, user.id)
        return m.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False


def settings_view(chat_id):
    c = gcfg(chat_id)
    lang = c["lang"]
    lname = "മലയാളം" if lang == "ml" else "English"
    dtxt = tx(lang, "gs_secs", n=c["delete"]) if c["delete"] else tx(lang, "gs_off")
    stxt = tx(lang, "gs_on") if c["on"] else tx(lang, "gs_disabled")
    markup = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(tx(lang, "gs_lang_btn", l=lname), callback_data="gs:lang")],
            [InlineKeyboardButton(tx(lang, "gs_del_btn", d=dtxt), callback_data="gs:del")],
            [InlineKeyboardButton(tx(lang, "gs_on_btn", s=stxt), callback_data="gs:on")],
        ]
    )
    return tx(lang, "gs_title", l=lname, d=dtxt, s=stxt), markup


@app.on_message(filters.group & filters.command("settings"))
async def settings_cmd(_, msg):
    anon = bool(msg.sender_chat and msg.sender_chat.id == msg.chat.id)  # anonymous admin
    if not (anon or await is_group_admin(msg.chat.id, msg.from_user)):
        r = await msg.reply_text(tx(gcfg(msg.chat.id)["lang"], "gs_admin_only"))
        return asyncio.create_task(auto_delete(r, msg))
    text, markup = settings_view(msg.chat.id)
    await msg.reply_text(text, reply_markup=markup)


@app.on_message(filters.private & filters.command("settings"))
async def settings_pm(_, msg):
    lang = get_lang(msg.from_user.id) if msg.from_user else "en"
    await msg.reply_text(tx(lang, "gs_pm"))


async def group_settings_cb(q):
    chat = q.message.chat
    if chat.type == ChatType.PRIVATE:
        return await q.answer()
    cfg = gcfg(chat.id)
    if not await is_group_admin(chat.id, q.from_user):
        return await q.answer(tx(cfg["lang"], "gs_admin_only"), show_alert=True)
    act = q.data[3:]
    if act == "lang":
        cfg["lang"] = "ml" if cfg["lang"] == "en" else "en"
    elif act == "del":
        cur = cfg["delete"]
        cfg["delete"] = (
            DELETE_CYCLE[(DELETE_CYCLE.index(cur) + 1) % len(DELETE_CYCLE)]
            if cur in DELETE_CYCLE
            else DELETE_CYCLE[0]
        )
    elif act == "on":
        cfg["on"] = not cfg["on"]
    GROUPS[str(chat.id)] = cfg
    await save_group(chat.id)
    await q.answer("✅")
    text, markup = settings_view(chat.id)
    try:
        await q.message.edit_text(text, reply_markup=markup)
    except Exception:
        pass


# ---------- GROUP ----------
@app.on_message(filters.group & filters.command(["start", "help"]))
async def grp_help(_, msg):
    cfg = gcfg(msg.chat.id)
    if not cfg["on"]:
        return
    reply = await msg.reply_text(tx(cfg["lang"], "grp_help"))
    asyncio.create_task(auto_delete(reply, msg))


@app.on_message(filters.group & filters.command("ott"))
async def grp_ott(_, msg):
    cfg = gcfg(msg.chat.id)
    if not cfg["on"]:
        return
    lang = cfg["lang"]
    name = " ".join(msg.command[1:]).strip()
    if not name:
        reply = await msg.reply_text(tx(lang, "ott_usage"))
        return asyncio.create_task(auto_delete(reply, msg))

    status = await msg.reply_text(tx(lang, "searching"))
    kind, items = await find_titles(name)
    if kind == "none":
        await status.edit_text(tx(lang, "not_found", q=esc(name)))
        sent = [status]
    elif kind == "fuzzy":
        lines = "\n".join(f"• {esc(opt_label(it, lang))}" for it in items)
        await status.edit_text(tx(lang, "fuzzy_grp", q=esc(name), lines=lines))
        sent = [status]
    else:
        note = ""
        if kind == "many":
            others = "\n".join(f"• {esc(opt_label(it, lang))}" for it in items[1:])
            note = tx(lang, "other_matches", lines=others)
            if BOT_USER:
                note += tx(lang, "pick_pm", u=BOT_USER)
        sent = await send_card(
            msg, items[0]["kind"], items[0]["id"], buttons=False, note=note, lang=lang
        )
        await status.delete()
    # delete reply + user cmd after 60s (needs admin)
    asyncio.create_task(auto_delete(*sent, msg))


@app.on_message(filters.group & filters.command("genre"))
async def grp_genre(_, msg):
    cfg = gcfg(msg.chat.id)
    if not cfg["on"]:
        return
    lang = cfg["lang"]
    en = await ensure_genres("en")
    shown = await ensure_genres(lang)
    key = " ".join(msg.command[1:]).lower().strip()
    gid = next(
        (i for g in (en, shown) for i, n in g.items() if n.lower() == key), None
    )
    if not gid:
        text = (
            tx(lang, "genres_head")
            + "\n".join(f"{GENRE_EMOJI.get(i, '🎞')} {esc(n)}" for i, n in shown.items())
            + tx(lang, "genres_use")
        )
    else:
        movies = await discover(gid, lang)
        d0 = today_ist()
        await enrich_digital(
            movies,
            (d0 - datetime.timedelta(days=30)).isoformat(),
            (d0 + datetime.timedelta(days=30)).isoformat(),
        )
        lines = [
            f"🎬 {esc(m['title'])} — {fmt_date(m.get('ott') or m['date'])}" for m in movies
        ]
        text = (
            tx(lang, "genre_head", e=GENRE_EMOJI.get(gid, "🎞"), g=esc(shown.get(gid, "")))
            + "\n"
            + ("\n".join(lines) or tx(lang, "nothing"))
        )
    reply = await msg.reply_text(text)
    asyncio.create_task(auto_delete(reply, msg))


# ---------- daily channel feed ----------
async def post_feed(chat):
    """post today's new OTT releases to channel. returns count posted"""
    lang = GROUP_LANG
    iso = today_ist().isoformat()
    movies, shows = await window_data(iso, iso, n_movies=12, n_shows=4, ml=(lang == "ml"))
    items = order_items(movies, [], lang)[:6] + shows[:4]
    if not items:
        return 0

    head = tx(lang, "feed_head") + f"\n<i>{today_ist():%A, %d %b %Y}</i>\n\n"
    head += "\n".join(f"• {esc(opt_label(it, lang))}" for it in items)
    if BOT_USER:
        head += tx(lang, "feed_bot", u=BOT_USER)
    await app.send_message(chat, head, disable_web_page_preview=True)

    for it in items:
        parts = await card_parts(it["kind"], it["id"], buttons=True, lang=lang)
        if not parts:
            continue
        try:
            await push(chat, *parts)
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


async def feed_once(chat):
    """post the daily feed and remember the date (for catch-up after downtime)"""
    n = await post_feed(chat)
    META["last_feed"] = today_ist().isoformat()
    await save_meta()
    return n


async def feed_loop():
    print(f"Daily feed on: {FEED_TARGET} at {FEED_HOUR:02d}:00 IST")
    # catch-up: bot was down at feed time on a day it should have posted
    last, now = META.get("last_feed"), datetime.datetime.now(IST)
    if last and last < now.date().isoformat() and now.hour >= FEED_HOUR:
        try:
            n = await feed_once(FEED_TARGET)
            print(f"Feed catch-up posted {n} items")
        except Exception as e:
            print("Feed catch-up error:", e)
            await alert("feed", f"Daily feed failed:\n<code>{short_err(e)}</code>")
    while True:
        run = next_run()
        await asyncio.sleep((run - datetime.datetime.now(IST)).total_seconds())
        try:
            n = await feed_once(FEED_TARGET)
            print(f"Feed posted {n} items")
        except Exception as e:
            print("Feed error:", e)
            await alert("feed", f"Daily feed failed:\n<code>{short_err(e)}</code>")
        await asyncio.sleep(60)


@app.on_message(filters.private & filters.command("feednow"))
async def feed_now(_, msg):
    if not (msg.from_user and is_admin(msg.from_user.id)):
        return await msg.reply_text("🚫 Admin only. Set <code>OWNER_ID</code> env.")
    if not FEED_TARGET:
        return await msg.reply_text("ℹ️ Set <code>FEED_CHANNEL</code> env first.")
    try:
        n = await feed_once(FEED_TARGET)
    except Exception as e:
        return await msg.reply_text(f"❌ Feed failed: <code>{esc(e)}</code>")
    await msg.reply_text(
        f"✅ Posted {n} item(s)." if n else "😕 Nothing releasing on OTT today."
    )


# ---------- OTT notify (admin only, PM) ----------
WATCH = {}  # "uid:kind:id" -> {uid, kind, id, title, announced}


async def load_watch():
    if DB is not None:
        try:
            async for doc in DB["watch"].find():
                key = doc.pop("_id")
                WATCH[key] = doc
            print(f"Watchlist loaded from MongoDB: {len(WATCH)}")
            return
        except Exception as e:
            print("Mongo watch load error:", e)
            await alert("db_watch_load", f"Mongo watch load error:\n<code>{short_err(e)}</code>")
    file_load(WATCH_FILE, WATCH)
    print(f"Watchlist loaded: {len(WATCH)}")


async def save_watch(key=None):
    """persist one item (MongoDB). Item missing from WATCH = delete it. Files: whole list."""
    if DB is not None and key is not None:
        try:
            if key in WATCH:
                await DB["watch"].replace_one({"_id": key}, dict(WATCH[key]), upsert=True)
            else:
                await DB["watch"].delete_one({"_id": key})
            return
        except Exception as e:
            print("Mongo watch save error:", e)
            await alert("db_watch_save", f"Mongo watch save error:\n<code>{short_err(e)}</code>")
    file_save(WATCH_FILE, WATCH)


def ott_state(d, kind):
    """returns (state, platforms, date). state: live | date | none"""
    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    flat = clean_providers(wp.get("flatrate", []))
    if flat:
        return "live", flat, None
    today = today_ist().isoformat()
    if kind == "movie":
        dates = []
        for c in d.get("release_dates", {}).get("results", []):
            if c["iso_3166_1"] == "IN":
                dates += [r["release_date"][:10] for r in c["release_dates"] if r["type"] == 4]
        up = sorted(x for x in dates if x >= today)
        if up:
            return "date", [], up[0]
        if dates:  # released, platform not listed yet
            return "date", [], max(dates)
    else:
        first = d.get("first_air_date") or ""
        if first and first >= today:
            return "date", [], first
    return "none", [], None


async def add_watch(uid, kind, mid):
    """returns plain text result"""
    d = await get_detail(kind, mid)
    title = d.get("title") or d.get("name")
    if not title:
        return "Could not load title. Try again."
    state, flat, date = ott_state(d, kind)
    if state == "live":
        return f"✅ {title} is already streaming on {', '.join(flat)}."
    if state == "date" and date and date <= today_ist().isoformat():
        return f"✅ {title} already released on OTT ({date}). Nothing to watch."
    key = f"{uid}:{kind}:{mid}"
    if key in WATCH:
        return f"🔔 Already watching {title}."
    WATCH[key] = {"uid": uid, "kind": kind, "id": mid, "title": title, "announced": date}
    await save_watch(key)
    info = f"OTT date {date}" if date else "no OTT date yet"
    return f"🔔 Watching {title}: {info}. I will PM you on updates."


def watch_view(uid):
    mine = [w for w in WATCH.values() if w["uid"] == uid]
    if not mine:
        return "📭 <b>Watchlist empty</b>\nUse <code>/notify name</code>", None
    lines, rows = [], []
    for w in mine:
        icon = "🎬" if w["kind"] == "movie" else "📺"
        when = short_date(w["announced"]) if w.get("announced") else "no date yet"
        lines.append(f"• {icon} {esc(w['title'])} — <i>{when}</i>")
        rows.append(
            [InlineKeyboardButton(f"❌ {w['title']}"[:60], callback_data=f"rm:{w['kind'][0]}:{w['id']}")]
        )
    return "🔔 <b>Your watchlist</b>\n" + "\n".join(lines), InlineKeyboardMarkup(rows)


@app.on_message(filters.private & filters.command("notify"))
async def notify_cmd(_, msg):
    uid = msg.from_user.id
    if not is_admin(uid):
        return await msg.reply_text("🔒 <b>Notify is admin only.</b>")
    name = " ".join(msg.command[1:]).strip()
    if not name:
        return await msg.reply_text(
            "🔔 Use: <code>/notify movie or series name</code>\nList: /watchlist"
        )
    kind, items = await find_titles(name)
    if kind == "none":
        return await msg.reply_text(NOT_FOUND.format(esc(name)))
    if kind == "one":
        return await msg.reply_text(
            esc(await add_watch(uid, items[0]["kind"], items[0]["id"]))
        )
    head = (
        f"🤔 <b>{len(items)} matches</b> for <i>{esc(name)}</i>\n<i>Which one to watch? 👇</i>"
        if kind == "many"
        else f"🔍 No exact match for <i>{esc(name)}</i>\n<b>Did you mean</b> 👇"
    )
    await msg.reply_text(head, reply_markup=choice_markup(items, "n"))


@app.on_message(filters.private & filters.command("watchlist"))
async def watchlist_cmd(_, msg):
    if not is_admin(msg.from_user.id):
        return await msg.reply_text("🔒 <b>Watchlist is admin only.</b>")
    text, markup = watch_view(msg.from_user.id)
    await msg.reply_text(text, reply_markup=markup)


async def check_watch():
    """PM admin on OTT date / date change / release. Released = alert once, then delete."""
    for key, w in list(WATCH.items()):
        lang = get_lang(w["uid"])
        d = await get_detail(w["kind"], w["id"])
        if not (d.get("title") or d.get("name")):
            continue
        state, flat, date = ott_state(d, w["kind"])
        today = today_ist().isoformat()
        reason, done = None, False
        if state == "live":
            reason = tx(lang, "al_live", x=" • ".join(esc(x) for x in flat))
            done = True
        elif date and date <= today:  # release day reached or passed
            reason = (
                tx(lang, "al_today") if date == today else tx(lang, "al_rel", d=fmt_date(date))
            )
            done = True
        elif date and date != w.get("announced"):
            reason = tx(lang, "al_date", d=fmt_date(date), c=countdown(date, lang))
            if w.get("announced"):
                reason = tx(lang, "al_changed") + reason
        if not reason:
            continue
        parts = await card_parts(
            w["kind"], w["id"], buttons=True,
            prefix=f"{tx(lang, 'al_head')}\n{reason}\n\n",
            note=("\n\n" + tx(lang, "al_removed")) if done else "",
            lang=lang,
        )
        if not parts:
            continue
        try:
            await push(w["uid"], *parts)
        except Exception as e:  # admin never started bot / blocked it: retry next round
            print("Notify error:", e)
            continue
        if done:
            WATCH.pop(key, None)  # free space
        else:
            w["announced"] = date
        await save_watch(key)
        await asyncio.sleep(1)


async def watch_loop():
    await asyncio.sleep(90)
    while True:
        try:
            if WATCH:
                await check_watch()
        except Exception as e:
            print("Watch error:", e)
            await alert("watch", f"Watchlist check failed:\n<code>{short_err(e)}</code>")
        await asyncio.sleep(CHECK_HOURS * 3600)


async def ping_loop():
    """hit our own public /health so free hosts (Koyeb/Render) do not sleep"""
    print(f"Self-ping on: {SELF_URL}/health every {PING_MINUTES} min")
    await asyncio.sleep(60)
    while True:
        try:
            await http().get(SELF_URL + "/health", timeout=15)
        except Exception as e:
            print("Self-ping failed:", e)
        await asyncio.sleep(PING_MINUTES * 60)


# ---------- inline mode: @bot name ----------
def short_status(d, kind, lang="en"):
    state, flat, date = ott_state(d, kind)
    if state == "live":
        return tx(lang, "in_live", x=", ".join(flat))
    if date:
        if date > today_ist().isoformat():
            return tx(lang, "in_date", d=short_date(date))
        return tx(lang, "in_rel", d=short_date(date))
    return tx(lang, "in_none_ott")


@app.on_inline_query()
async def inline_search(_, q):
    lang = get_lang(q.from_user.id)
    text = (q.query or "").strip()
    pm = dict(switch_pm_text=tx(lang, "in_open"), switch_pm_parameter="inline")
    if len(text) < 2:
        return await q.answer([], cache_time=1, is_personal=True, **pm)
    # inline shows several close matches (sequels, remakes), not one exact hit
    found = {}
    for lst in await asyncio.gather(_search("movie", text), _search("tv", text)):
        for it in lst:
            found[(it["kind"], it["id"])] = it
    ranked = sorted(found.values(), key=lambda it: (score(text, it), it["pop"]), reverse=True)
    items = [it for it in ranked if score(text, it) >= 0.5][:5]
    if not items or score(text, items[0]) < 0.8:  # typo: use spell-check search
        _, items = await find_titles(text)
    if not items:
        return await q.answer(
            [], cache_time=5, is_personal=True,
            switch_pm_text=tx(lang, "in_none"), switch_pm_parameter="inline",
        )
    items = items[:5]
    details = await asyncio.gather(*[get_detail(it["kind"], it["id"], lang) for it in items])
    results = []
    for it, d in zip(items, details):
        if not (d.get("title") or d.get("name")):
            continue
        caption, poster, rows = build_card(d, it["kind"], lang)
        body = caption
        if poster:  # invisible link -> Telegram shows the poster as link preview
            body = f'<a href="{poster}">​</a>' + caption
        results.append(
            InlineQueryResultArticle(
                id=f"{it['kind'][0]}{it['id']}",
                title=opt_label(it, lang),
                description=short_status(d, it["kind"], lang),
                input_message_content=InputTextMessageContent(
                    body, parse_mode=ParseMode.HTML, disable_web_page_preview=not poster
                ),
                thumb_url=poster.replace("/w500/", "/w92/") if poster else None,
                reply_markup=InlineKeyboardMarkup(rows) if rows else None,
            )
        )
    await q.answer(results, cache_time=30, is_personal=True, **pm)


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
    await db_init()
    await load_watch()
    await load_prefs()
    await load_meta()
    await load_groups()
    tasks = [asyncio.create_task(watch_loop())]
    if FEED_TARGET:
        tasks.append(asyncio.create_task(feed_loop()))
    if SELF_URL:
        tasks.append(asyncio.create_task(ping_loop()))
    await idle()
    for t_ in tasks:
        t_.cancel()
    await app.stop()
    await runner.cleanup()


if __name__ == "__main__":
    LOOP.run_until_complete(main())
