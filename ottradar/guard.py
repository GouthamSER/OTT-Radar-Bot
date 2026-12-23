"""Flood control and ban list. Admins are never limited or banned."""
import time
from collections import deque
from ottradar.config import ADMINS, RATE_LIMIT, RATE_WINDOW, is_admin
from ottradar.storage import META, save_meta

_hits = {}    # key -> deque[timestamps]
_warned = {}  # key -> last warning time


def banned_set():
    return {int(x) for x in META.get("banned", []) if str(x).lstrip("-").isdigit()}


def is_banned(uid):
    return bool(uid) and uid in banned_set() and not is_admin(uid)


async def ban(uid):
    """Returns False if already banned or user is admin."""
    if is_admin(uid):
        return False
    cur = banned_set()
    if uid in cur:
        return False
    cur.add(uid)
    META["banned"] = sorted(cur)
    await save_meta()
    return True


async def unban(uid):
    cur = banned_set()
    if uid not in cur:
        return False
    cur.discard(uid)
    META["banned"] = sorted(cur)
    await save_meta()
    return True


def _prune(now, window):
    if len(_hits) < 2000:
        return
    for k in [k for k, dq in _hits.items() if not dq or now - dq[-1] > window]:
        _hits.pop(k, None)
        _warned.pop(k, None)


def throttle(uid, bucket="msg", limit=None, window=None):
    """Sliding window. Returns 0 if allowed, else seconds to wait."""
    limit = RATE_LIMIT if limit is None else limit
    window = RATE_WINDOW if window is None else window
    if not limit or not uid or uid in ADMINS:
        return 0
    now = time.monotonic()
    _prune(now, window)
    dq = _hits.setdefault((bucket, uid), deque())
    while dq and now - dq[0] > window:
        dq.popleft()
    if len(dq) >= limit:
        return int(window - (now - dq[0])) + 1
    dq.append(now)
    return 0


def should_warn(uid, bucket="msg", every=10):
    """True at most once per `every` seconds per user, so warnings do not spam."""
    now = time.monotonic()
    key = (bucket, uid)
    if now - _warned.get(key, -1e9) >= every:
        _warned[key] = now
        return True
    return False
