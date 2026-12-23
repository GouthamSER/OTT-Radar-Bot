"""Configuration and constants for OTT Radar Bot."""
import os
import re
import time
import datetime

START_TIME = time.time()

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

DELETE_AFTER = 60  # default seconds, group only
DELETE_CYCLE = [30, 60, 120, 0]  # 0 = off
ALERT_COOLDOWN = 3600  # seconds between repeated admin alerts
CACHE_TTL = 600  # 10 min
CACHE_MAX = 500
PROVIDER_CACHE_TTL = 21600  # 6 hours
RATE_LIMIT = max(0, int(os.environ.get("RATE_LIMIT") or 8))  # requests per window, 0 = off
RATE_WINDOW = max(1, int(os.environ.get("RATE_WINDOW") or 20))  # seconds

API_ID = int(os.environ.get("API_ID") or 0)
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
TMDB_KEY = os.environ.get("TMDB_KEY", "")
PORT = int(os.environ.get("PORT", 8000))
FEED_HOUR = int(os.environ.get("FEED_HOUR", 2))
CHECK_HOURS = int(os.environ.get("CHECK_HOURS", 6))
PING_MINUTES = int(os.environ.get("PING_MINUTES", 10))

ADMINS = {int(x) for x in re.findall(r"\d+", os.environ.get("OWNER_ID", ""))}

PUBLIC_WATCHLIST = os.environ.get("PUBLIC_WATCHLIST", "true").strip().lower() not in (
    "0", "false", "no", "off",
)
MAX_WATCH_PER_USER = max(1, int(os.environ.get("MAX_WATCH_PER_USER", 10)))
SET_COMMANDS = os.environ.get("SET_COMMANDS", "true").strip().lower() not in (
    "0", "false", "no", "off",
)

WATCH_FILE = os.environ.get("WATCH_FILE", "watchlist.json")
PREFS_FILE = os.environ.get("PREFS_FILE", "prefs.json")
META_FILE = os.environ.get("META_FILE", "meta.json")
GROUPS_FILE = os.environ.get("GROUPS_FILE", "groups.json")
USERS_FILE = os.environ.get("USERS_FILE", "users.json")

MONGO_URI = (os.environ.get("MONGO_URI") or os.environ.get("MONGODB_URI") or "").strip()
MONGO_DB = os.environ.get("MONGO_DB", "ottradar")


def detect_self_url():
    """Public URL of this service, pinged to keep free hosts awake."""
    u = os.environ.get("SELF_URL") or os.environ.get("RENDER_EXTERNAL_URL") or ""
    if not u and os.environ.get("KOYEB_PUBLIC_DOMAIN"):
        u = "https://" + os.environ["KOYEB_PUBLIC_DOMAIN"]
    return u.strip().rstrip("/")


def parse_chat(v):
    v = (v or "").strip()
    if not v:
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    return v if v.startswith("@") else "@" + v


SELF_URL = detect_self_url()
GROUP_LANG = (
    "ml"
    if os.environ.get("GROUP_LANG", "en").strip().lower() in ("ml", "mal", "malayalam")
    else "en"
)
FEED_TARGET = parse_chat(os.environ.get("FEED_CHANNEL"))


def is_admin(uid):
    return uid in ADMINS


def validate_required():
    missing = []
    if not API_ID:
        missing.append("API_ID")
    if not API_HASH:
        missing.append("API_HASH")
    if not BOT_TOKEN:
        missing.append("BOT_TOKEN")
    if not TMDB_KEY:
        missing.append("TMDB_KEY")
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")


GENRE_EMOJI = {
    28: "💥", 12: "🧭", 16: "🎨", 35: "😂", 80: "🕵️", 99: "🎥", 18: "🎭",
    10751: "👨‍👩‍👧", 14: "🧙", 36: "📜", 27: "👻", 10402: "🎵", 9648: "🔍",
    10749: "💕", 878: "🚀", 10770: "📺", 53: "😱", 10752: "⚔️", 37: "🤠",
    # TV-specific genres
    10759: "💥", 10762: "🧒", 10763: "📰", 10764: "🎤", 10765: "🚀",
    10766: "📺", 10767: "🎙", 10768: "⚔️",
}

REGIONAL = {
    "ml": "🌴",
    "ta": "🪔",
    "hi": "🎬",
    "te": "⚡",
    "kn": "🌟",
}

REGIONAL_CMD_MAP = {
    "malayalam": "ml",
    "tamil": "ta",
    "hindi": "hi",
    "telugu": "te",
    "kannada": "kn",
}

# Dynamic TMDB watch provider lookup keywords for India (region=IN)
PLATFORMS = {
    "netflix": {"name": "Netflix", "emoji": "🔴", "match": ["netflix"]},
    "prime": {"name": "Prime Video", "emoji": "🔵", "match": ["amazon prime video", "prime video"]},
    "hotstar": {"name": "JioHotstar", "emoji": "⭐", "match": ["jiohotstar", "disney+ hotstar", "hotstar"]},
    "sonyliv": {"name": "SonyLIV", "emoji": "🟠", "match": ["sony liv", "sonyliv"]},
    "zee5": {"name": "ZEE5", "emoji": "🟣", "match": ["zee5"]},
    "manorama": {"name": "ManoramaMAX", "emoji": "🌴", "match": ["manoramamax", "manorama max"]},
    "sunnxt": {"name": "Sun NXT", "emoji": "☀️", "match": ["sun nxt", "sunnxt"]},
    "aha": {"name": "Aha", "emoji": "🟡", "match": ["aha"]},
    "jiocinema": {"name": "JioCinema", "emoji": "🎬", "match": ["jiocinema", "jio cinema"]},
    "lionsgate": {"name": "Lionsgate Play", "emoji": "🦁", "match": ["lionsgate"]},
    "apple": {"name": "Apple TV+", "emoji": "🍎", "match": ["apple tv+", "apple tv plus", "apple tv"]},
    "mubi": {"name": "MUBI", "emoji": "🎞", "match": ["mubi"]},
}

MENU_CMDS = ["start", "genre", "help"]
ALL_CMDS = MENU_CMDS + [
    "ott", "upcoming", "trending", "theatres", "platform",
    "feednow", "notify", "watchlist", "lang",
    "malayalam", "tamil", "hindi", "telugu", "kannada",
    "settings", "stats", "broadcast",
    "random", "actor", "ban", "unban", "banlist",
]
