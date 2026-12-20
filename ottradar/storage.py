"""Persistence layer: MongoDB (if MONGO_URI set) with atomic JSON file fallback."""
import json
import os
import time
from ottradar.config import (
    ADMINS,
    ALERT_COOLDOWN,
    GROUP_LANG,
    GROUPS_FILE,
    META_FILE,
    MONGO_DB,
    MONGO_URI,
    PREFS_FILE,
    USERS_FILE,
    WATCH_FILE,
    DELETE_AFTER,
)
from ottradar.texts import esc

DB = None  # motor database, or None -> JSON files
_alert_last = {}
_send_admin_fn = None

WATCH = {}   # "uid:kind:id" -> {uid, kind, id, title, announced, alerted_today?}
PREFS = {}   # str(uid) -> "en" | "ml"
META = {}    # {"last_feed": "YYYY-MM-DD"}
GROUPS = {}  # str(chat_id) -> {"lang": "en|ml", "delete": secs, "on": bool}
USERS = {}   # str(uid) -> {"name": str, "seen": int}


def register_admin_sender(fn):
    """Register async callback(uid, text) used to PM admins on errors."""
    global _send_admin_fn
    _send_admin_fn = fn


def short_err(e):
    return esc(str(e)[:250])


def storage_name():
    return f"MongoDB ({MONGO_DB})" if DB is not None else "JSON files"


async def alert(key, text):
    """PM admins about a problem. Same key at most once per hour."""
    now = time.time()
    if now - _alert_last.get(key, 0) < ALERT_COOLDOWN:
        return
    _alert_last[key] = now
    print("ALERT:", key, text)
    if _send_admin_fn is None:
        return
    for uid in ADMINS:
        try:
            await _send_admin_fn(uid, f"⚠️ <b>OTT Radar alert</b>\n{text}")
        except Exception:
            pass


def file_load(path, target):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                target.update(data)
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
        await alert(
            "db_init",
            f"MongoDB failed at start. Using files (lost on redeploy).\n<code>{short_err(e)}</code>",
        )


def gcfg(chat_id):
    """Settings for one group, filled with defaults."""
    c = GROUPS.get(str(chat_id), {})
    return {
        "lang": c.get("lang", GROUP_LANG),
        "delete": c.get("delete", DELETE_AFTER),
        "on": c.get("on", True),
    }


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
    """Persist one item (MongoDB) or full list (JSON fallback)."""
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


async def load_users():
    if DB is not None:
        try:
            async for doc in DB["users"].find():
                USERS[doc.pop("_id")] = doc
            return
        except Exception as e:
            print("Mongo users load error:", e)
            await alert("db_users", f"Mongo users error:\n<code>{short_err(e)}</code>")
    file_load(USERS_FILE, USERS)


async def track_user(uid, name=""):
    """Track unique PM users for /stats and /broadcast."""
    if not uid:
        return
    key = str(uid)
    now = int(time.time())
    existing = USERS.get(key)
    # Only persist when user is new or name changed (or >1 day since last seen write)
    if existing and existing.get("name") == name and now - existing.get("seen", 0) < 86400:
        return
    USERS[key] = {"name": name or (existing or {}).get("name", ""), "seen": now}
    if DB is not None:
        try:
            await DB["users"].replace_one({"_id": key}, dict(USERS[key]), upsert=True)
            return
        except Exception as e:
            print("Mongo users save error:", e)
    file_save(USERS_FILE, USERS)


async def load_all():
    await db_init()
    await load_watch()
    await load_prefs()
    await load_meta()
    await load_groups()
    await load_users()
