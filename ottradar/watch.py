"""Watchlist & OTT release alert engine (public or admin-only toggle)."""
import asyncio
import datetime
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from ottradar.config import MAX_WATCH_PER_USER, PUBLIC_WATCHLIST, is_admin
from ottradar.storage import WATCH, get_lang, save_watch
from ottradar.texts import countdown, esc, fmt_date, short_date, today_ist, tx
from ottradar.tmdb import clean_providers, get_detail

STALE_AFTER_DAYS = 14  # drop past-dated movie watch items if no platform appears after 14 days


def can_watch(uid):
    return is_admin(uid) or PUBLIC_WATCHLIST


def user_watches(uid):
    return [w for w in WATCH.values() if w.get("uid") == uid]


def ott_state(d, kind):
    """Returns dict: {state, platforms, date, ep}.
    state: live | date | rent | next_ep | none
    """
    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    flat = clean_providers(wp.get("flatrate", []))
    if flat:
        return {"state": "live", "platforms": flat, "date": None, "ep": None}

    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))
    today = today_ist().isoformat()

    if kind == "movie":
        dates = []
        for c in d.get("release_dates", {}).get("results", []):
            if c.get("iso_3166_1") == "IN":
                dates += [
                    (r.get("release_date") or "")[:10]
                    for r in c.get("release_dates", [])
                    if r.get("type") == 4 and r.get("release_date")
                ]
        up = sorted(x for x in dates if x >= today)
        if up:
            return {"state": "date", "platforms": rent, "date": up[0], "ep": None}
        if rent:
            return {"state": "rent", "platforms": rent, "date": max(dates) if dates else None, "ep": None}
        if dates:
            return {"state": "date", "platforms": [], "date": max(dates), "ep": None}
    else:
        first = d.get("first_air_date") or ""
        if first and first >= today:
            return {"state": "date", "platforms": rent, "date": first, "ep": None}
        nxt = d.get("next_episode_to_air") or {}
        if nxt.get("air_date") and nxt["air_date"] >= today:
            ep = (nxt.get("season_number", "?"), nxt.get("episode_number", "?"))
            return {"state": "next_ep", "platforms": rent, "date": nxt["air_date"], "ep": ep}
        if rent:
            return {"state": "rent", "platforms": rent, "date": None, "ep": None}
    return {"state": "none", "platforms": [], "date": None, "ep": None}


async def add_watch(uid, kind, mid):
    """Add a movie/TV title to user's watchlist. Returns localized plain text."""
    lang = get_lang(uid)
    if not can_watch(uid):
        return tx(lang, "admin_only_short")
    key = f"{uid}:{kind}:{mid}"
    if key in WATCH:
        return tx(lang, "wl_already", t=WATCH[key].get("title", ""))
    if not is_admin(uid) and len(user_watches(uid)) >= MAX_WATCH_PER_USER:
        return tx(lang, "wl_limit", max=MAX_WATCH_PER_USER)

    d = await get_detail(kind, mid, lang)
    title = d.get("title") or d.get("name")
    if not title:
        return tx(lang, "could_not")

    st = ott_state(d, kind)
    today = today_ist().isoformat()
    if st["state"] == "live":
        return tx(lang, "wl_live", t=title, x=", ".join(st["platforms"]))
    if st["state"] == "date" and st["date"] and st["date"] < today:
        return tx(lang, "wl_released", t=title, d=st["date"])

    WATCH[key] = {
        "uid": uid,
        "kind": kind,
        "id": mid,
        "title": title,
        "announced": st["date"],
        "alerted_today": None,
        "alerted_rent": st["state"] == "rent",
    }
    await save_watch(key)
    info = (
        tx(lang, "wl_info_date", d=st["date"])
        if st["date"]
        else tx(lang, "wl_info_none")
    )
    return tx(lang, "wl_added", t=title, info=info)


def watch_view(uid):
    lang = get_lang(uid)
    mine = user_watches(uid)
    if not mine:
        return tx(lang, "wl_empty"), None
    lines, rows = [], []
    for w in mine:
        icon = "🎬" if w["kind"] == "movie" else "📺"
        when = short_date(w["announced"]) if w.get("announced") else tx(lang, "wl_no_date")
        lines.append(f"• {icon} {esc(w['title'])} — <i>{when}</i>")
        rows.append(
            [
                InlineKeyboardButton(
                    f"❌ {w['title']}"[:60], callback_data=f"rm:{w['kind'][0]}:{w['id']}"
                )
            ]
        )
    if is_admin(uid):
        head = tx(lang, "wl_head_admin", n=len(mine))
    else:
        head = tx(lang, "wl_head", n=len(mine), max=MAX_WATCH_PER_USER)
    return head + "\n" + "\n".join(lines), InlineKeyboardMarkup(rows)


async def _push_safe(app, uid, *parts):
    from ottradar.cards import push

    try:
        return await push(app, uid, *parts)
    except FloodWait as fw:
        await asyncio.sleep(fw.value + 1)
        return await push(app, uid, *parts)


async def check_watch(app):
    """PM users on OTT date / rent / episode / release. Keeps movie alive until platform lists."""
    from ottradar.cards import card_parts

    today_dt = today_ist()
    today = today_dt.isoformat()

    for key, w in list(WATCH.items()):
        uid = w["uid"]
        lang = get_lang(uid)
        d = await get_detail(w["kind"], w["id"], lang)
        if not (d.get("title") or d.get("name")):
            continue
        st = ott_state(d, w["kind"])
        state, plats, date, ep = st["state"], st["platforms"], st["date"], st["ep"]

        reason = None
        done = False
        changed = False

        if state == "live":
            reason = tx(lang, "al_live", x=" • ".join(esc(x) for x in plats))
            done = True
        elif state == "rent" and not w.get("alerted_rent"):
            reason = tx(lang, "al_rent", x=" • ".join(esc(x) for x in plats))
            w["alerted_rent"] = True
            changed = True
        elif state == "date" and date:
            if date == today and w.get("alerted_today") != today:
                # Notify on release day, but KEEP watching until platform goes live!
                reason = tx(lang, "al_today")
                w["alerted_today"] = today
                w["announced"] = date
                changed = True
            elif date < today:
                # Past release date without flatrate provider listed yet
                try:
                    age = (today_dt - datetime.date.fromisoformat(date)).days
                except Exception:
                    age = STALE_AFTER_DAYS
                if w.get("alerted_today") != date:
                    reason = tx(lang, "al_rel", d=fmt_date(date))
                    w["alerted_today"] = date
                    w["announced"] = date
                    changed = True
                    if age >= STALE_AFTER_DAYS:
                        done = True
                elif age >= STALE_AFTER_DAYS:
                    WATCH.pop(key, None)
                    await save_watch(key)
                    continue
            elif date > today and date != w.get("announced"):
                reason = tx(lang, "al_date", d=fmt_date(date), c=countdown(date, lang))
                if w.get("announced"):
                    reason = tx(lang, "al_changed") + reason
                w["announced"] = date
                changed = True
        elif state == "next_ep" and date and date != w.get("announced"):
            s, e = ep or ("?", "?")
            reason = tx(lang, "al_next_ep", s=s, e=e, d=fmt_date(date), c=countdown(date, lang))
            w["announced"] = date
            changed = True

        if not reason:
            continue

        parts = await card_parts(
            w["kind"],
            w["id"],
            buttons=True,
            prefix=f"{tx(lang, 'al_head')}\n{reason}\n\n",
            note=("\n\n" + tx(lang, "al_removed")) if done else "",
            lang=lang,
        )
        if not parts:
            continue
        try:
            await _push_safe(app, uid, *parts)
        except Exception as e:
            print("Notify error:", e)
            continue
        if done:
            WATCH.pop(key, None)
            await save_watch(key)
        elif changed:
            await save_watch(key)
        await asyncio.sleep(1)
