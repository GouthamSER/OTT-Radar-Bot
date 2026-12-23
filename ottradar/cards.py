"""Card rendering, safe HTML truncation, and list formatters."""
import datetime
import re
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from ottradar.config import PLATFORMS
from ottradar.texts import (
    countdown,
    esc,
    fmt_date,
    lang_name,
    short_date,
    today_ist,
    tx,
)
from ottradar.tmdb import (
    cbdata,
    clean_providers,
    get_detail,
    movie_platform_hint,
    opt_label,
    region_platforms,
)

_TAG_RE = re.compile(r"<(/?)([a-zA-Z0-9]+)(?:\s[^>]*)?>|&[a-zA-Z0-9#]+;")


def safe_truncate_html(text, limit=1020):
    """Truncate HTML string safely without cutting inside tags/entities or leaving unclosed tags."""
    if len(text) <= limit:
        return text
    # First walk tokens to reserve space for closing tags + ellipsis
    out = []
    stack = []
    visible_limit = max(0, limit - 1)  # room for "…"
    pos = 0
    cur_len = 0
    while pos < len(text):
        m = _TAG_RE.search(text, pos)
        chunk_end = m.start() if m else len(text)
        chunk = text[pos:chunk_end]
        closing_cost = sum(len(f"</{tag}>") for tag in stack)
        if cur_len + len(chunk) + closing_cost > visible_limit:
            room = max(0, visible_limit - cur_len - closing_cost)
            trimmed = chunk[:room]
            if " " in trimmed:
                trimmed = trimmed.rsplit(" ", 1)[0]
            out.append(trimmed)
            if out and trimmed:
                out.append("…")
            elif out:
                out.append("…")
            break
        out.append(chunk)
        cur_len += len(chunk)
        if not m:
            break
        tok = m.group(0)
        closing_cost = sum(len(f"</{tag}>") for tag in stack)
        if tok.startswith("&"):
            if cur_len + len(tok) + closing_cost > visible_limit:
                out.append("…")
                break
            out.append(tok)
            cur_len += len(tok)
        else:
            is_close = bool(m.group(1))
            tag = m.group(2).lower()
            extra_close = 0 if is_close else len(f"</{tag}>")
            if cur_len + len(tok) + closing_cost + extra_close > visible_limit:
                out.append("…")
                break
            out.append(tok)
            cur_len += len(tok)
            if is_close:
                if tag in stack:
                    # pop back to matching tag
                    idx = len(stack) - 1 - stack[::-1].index(tag)
                    stack = stack[:idx]
            elif tag not in ("br", "hr"):
                stack.append(tag)
        pos = m.end()
    for tag in reversed(stack):
        out.append(f"</{tag}>")
    return "".join(out)


def extract_cert(d, kind):
    """Extract India age certification (U, UA, A, U/A 16+, etc.) if available."""
    if kind == "movie":
        for c in d.get("release_dates", {}).get("results", []):
            if c.get("iso_3166_1") == "IN":
                for r in c.get("release_dates", []):
                    cert = (r.get("certification") or "").strip()
                    if cert:
                        return cert
    else:
        for c in d.get("content_ratings", {}).get("results", []):
            if c.get("iso_3166_1") == "IN":
                cert = (c.get("rating") or "").strip()
                if cert:
                    return cert
    return ""


def plat_line(names, source, lang, fallback):
    """Platform line for a title with no live India platform."""
    if names and source == "note":
        return tx(lang, "plat_note", x=" • ".join(esc(x) for x in names))
    if names and source == "region":
        return tx(lang, "plat_region", x=" • ".join(esc(x) for x in names))
    return tx(lang, fallback)


def movie_status(d, wp, lang="en"):
    flat = clean_providers(wp.get("flatrate", []))
    rent = clean_providers(wp.get("rent", []) + wp.get("buy", []))

    digital, theatre = [], []
    for c in d.get("release_dates", {}).get("results", []):
        if c.get("iso_3166_1") == "IN":
            for r in c.get("release_dates", []):
                dt = (r.get("release_date") or "")[:10]
                if not dt:
                    continue
                if r.get("type") == 4:
                    digital.append(dt)
                elif r.get("type") in (2, 3):
                    theatre.append(dt)
    today = today_ist().isoformat()
    future_dig = sorted(x for x in digital if x >= today)
    past_dig = sorted(x for x in digital if x < today)

    if flat:
        return tx(lang, "streaming") + "\n📺 " + " • ".join(esc(x) for x in flat)
    hint_names, hint_src = movie_platform_hint(d)
    if future_dig:
        head = tx(lang, "today_ott") if future_dig[0] == today else tx(lang, "soon")
        return (
            f"{head}\n"
            f"📅 {fmt_date(future_dig[0])} · {countdown(future_dig[0], lang)}\n"
            + plat_line(hint_names, hint_src, lang, "plat_na")
        )
    if rent:
        return tx(lang, "rent") + "\n📺 " + " • ".join(esc(x) for x in rent)
    if past_dig:
        return (
            tx(lang, "released_ott", d=fmt_date(past_dig[-1]))
            + "\n"
            + plat_line(hint_names, hint_src, lang, "plat_unlisted")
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
            + plat_line(region_platforms(d), "region", lang, "plat_na")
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
                lang,
                "latest",
                s=last.get("season_number", "?"),
                e=last.get("episode_number", "?"),
                d=fmt_date(last["air_date"]),
            )
        )
    if nxt.get("air_date"):
        lines.append(
            tx(
                lang,
                "next",
                s=nxt.get("season_number", "?"),
                e=nxt.get("episode_number", "?"),
                d=fmt_date(nxt["air_date"]),
                c=countdown(nxt["air_date"], lang),
            )
        )
    elif d.get("status") == "Ended":
        lines.append(tx(lang, "ended"))
    elif d.get("status") == "Canceled":
        lines.append(tx(lang, "canceled"))
    return "\n".join(lines)


def build_card(d, kind="movie", lang="en"):
    """Returns (caption_html, poster_url, button_rows)."""
    is_tv = kind == "tv"
    mid = d.get("id")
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
    orig_lang = lang_name(d.get("original_language") or "", lang)
    if orig_lang:
        meta.append(f"🗣 {esc(orig_lang)}")
    cert = extract_cert(d, kind)
    if cert:
        meta.append(f"🔞 {esc(cert)}" if cert.upper() in ("A", "R", "18", "NC-17") else f"🏷 {esc(cert)}")
    meta_line = " • ".join(meta)

    genres = " • ".join(esc(g["name"]) for g in d.get("genres", []))
    genre_line = f"🎭 {genres}" if genres else ""

    cast = [c.get("name") for c in (d.get("credits", {}).get("cast") or [])[:4] if c.get("name")]
    cast_line = tx(lang, "cast_line", names=esc(", ".join(cast))) if cast else ""

    wp = d.get("watch/providers", {}).get("results", {}).get("IN", {})
    status = tv_status(d, wp, lang) if is_tv else movie_status(d, wp, lang)

    tagline = (d.get("tagline") or "").strip()
    tag_line = f"💬 <i>“{esc(tagline)}”</i>" if tagline and len(tagline) <= 90 else ""

    ov = (d.get("overview") or "").strip()
    if len(ov) > 200:
        ov = ov[:197].rsplit(" ", 1)[0] + "…"
    ov_line = f"<i>{esc(ov)}</i>" if ov else ""

    parts = [head, meta_line, genre_line, cast_line, "", status]
    if tag_line:
        parts += ["", tag_line]
    if ov_line:
        parts += ["", ov_line]

    cleaned = []
    for p in parts:
        if p:
            cleaned.append(p)
        elif cleaned and cleaned[-1] != "":
            cleaned.append("")
    caption = safe_truncate_html("\n".join(cleaned), 1020)

    poster = (
        f"https://image.tmdb.org/t/p/w500{d['poster_path']}"
        if d.get("poster_path")
        else None
    )

    rows = []
    row1 = []
    yt = next(
        (
            v["key"]
            for v in d.get("videos", {}).get("results", [])
            if v.get("site") == "YouTube" and v.get("type") == "Trailer"
        ),
        None,
    )
    if yt:
        row1.append(InlineKeyboardButton(tx(lang, "trailer"), url=f"https://youtu.be/{yt}"))
    if wp.get("link"):
        row1.append(InlineKeyboardButton(tx(lang, "watch"), url=wp["link"]))
    if row1:
        rows.append(row1)

    row2 = []
    imdb_id = (d.get("external_ids") or {}).get("imdb_id")
    if imdb_id:
        row2.append(
            InlineKeyboardButton(tx(lang, "imdb"), url=f"https://www.imdb.com/title/{imdb_id}/")
        )
    if mid:
        row2.append(
            InlineKeyboardButton(
                tx(lang, "similar_btn"),
                callback_data=f"sim:{'m' if kind == 'movie' else 't'}:{mid}",
            )
        )
    if row2:
        rows.append(row2)

    return caption, poster, rows


async def card_parts(
    kind, mid, buttons=True, note="", prefix="", notify_btn=False, lang="en", extra_rows=None
):
    d = await get_detail(kind, mid, lang)
    if not (d.get("title") or d.get("name")):
        return None
    caption, poster, rows = build_card(d, kind, lang)
    if prefix:
        caption = safe_truncate_html(caption, 1020 - len(prefix))
    if notify_btn:
        rows = rows + [
            [InlineKeyboardButton(tx(lang, "notify_btn"), callback_data=f"n{kind[0]}:{mid}")]
        ]
    if extra_rows:
        rows = rows + list(extra_rows)
    markup = InlineKeyboardMarkup(rows) if (buttons and rows) else None
    full_caption = prefix + caption + note
    return full_caption, poster, markup


async def send_card(
    msg, kind, mid, buttons, note="", notify_btn=False, lang="en", prefix="", extra_rows=None
):
    parts = await card_parts(
        kind, mid, buttons, note, prefix=prefix, notify_btn=notify_btn, lang=lang,
        extra_rows=extra_rows,
    )
    if not parts:
        return [await msg.reply_text(tx(lang, "could_not"))]
    caption, poster, markup = parts
    if poster and len(caption) <= 1024:
        try:
            return [await msg.reply_photo(poster, caption=caption, reply_markup=markup)]
        except Exception:
            pass
    text = safe_truncate_html(caption, 4090)
    return [await msg.reply_text(text, reply_markup=markup, disable_web_page_preview=True)]


async def push(app, chat, caption, poster, markup):
    """Send card to any chat (channel / user PM)."""
    if poster and len(caption) <= 1024:
        try:
            return await app.send_photo(chat, poster, caption=caption, reply_markup=markup)
        except Exception:
            pass
    text = safe_truncate_html(caption, 4090)
    return await app.send_message(
        chat, text, reply_markup=markup, disable_web_page_preview=True
    )


def choice_markup(items, prefix="", lang="en"):
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=prefix + cbdata(it))]
            for it in items
        ]
    )


def order_items(movies, shows, lang="en"):
    """Display order: Malayalam films first in ml mode."""
    if lang == "ml":
        movies = [m for m in movies if m["lang"] == "ml"] + [
            m for m in movies if m["lang"] != "ml"
        ]
    return movies + shows


def upcoming_text(movies, shows, days=7, lang="en"):
    d0 = today_ist()
    if days == 0:
        label = tx(lang, "win_today")
        sub = f"<i>{d0:%d %b %Y}</i>"
    elif days >= 30:
        label = tx(lang, "win_month")
        e = d0 + datetime.timedelta(days=days)
        sub = f"<i>{d0:%d %b} – {e:%d %b}</i>"
    else:
        label = tx(lang, "win_week")
        e = d0 + datetime.timedelta(days=days)
        sub = f"<i>{d0:%d %b} – {e:%d %b}</i>"

    out = [tx(lang, "up_title", label=label), sub]

    def line(it, d):
        name = lang_name(it["lang"], lang)
        return (
            f"• <code>{short_date(d)}</code> {esc(it['title'])}"
            + (f" <i>({name})</i>" if name else "")
            + (f" · 📺 {esc(it['plat'])}" if it.get("plat") else "")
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


def regional_text(movies, shows, code, lang="en"):
    d0 = today_ist()
    e = d0 + datetime.timedelta(days=7)
    out = [tx(lang, "rg_title", n=lang_name(code, lang)), f"<i>{d0:%d %b} – {e:%d %b}</i>"]

    def line(it, d):
        return f"• <code>{short_date(d)}</code> {esc(it['title'])}" + (
            f" · 📺 {esc(it['plat'])}" if it.get("plat") else ""
        )

    if movies:
        out += ["", tx(lang, "sec_movies")] + [line(m, m["ott"]) for m in movies]
    if shows:
        out += ["", tx(lang, "sec_series")] + [line(x, x["date"]) for x in shows]
    if not movies and not shows:
        out += ["", tx(lang, "up_empty")]
    return "\n".join(out)


def trending_text(items, window="week", lang="en"):
    wlabel = tx(lang, "btn_day") if window == "day" else tx(lang, "btn_week")
    out = [tx(lang, "tr_title", w=wlabel)]
    if not items:
        out += ["", tx(lang, "nothing")]
    else:
        out.append("")
        for i, it in enumerate(items, 1):
            out.append(f"{i}. {esc(opt_label(it, lang))}")
    return "\n".join(out)


def theatres_text(items, mode="now", lang="en"):
    head = tx(lang, "th_now_title") if mode == "now" else tx(lang, "th_soon_title")
    out = [head]
    if not items:
        out += ["", tx(lang, "nothing")]
    else:
        out.append("")
        for it in items:
            d = short_date(it["date"]) if it["date"] else "—"
            name = lang_name(it["lang"], lang)
            out.append(
                f"• <code>{d}</code> {esc(it['title'])}" + (f" <i>({name})</i>" if name else "")
            )
    return "\n".join(out)


def platform_text(plat_key, items, kind="movie", lang="en"):
    info = PLATFORMS[plat_key]
    kind_lbl = tx(lang, "kind_tv") if kind == "tv" else tx(lang, "kind_movies")
    out = [tx(lang, "pl_title", e=info["emoji"], n=info["name"], kind_lbl=kind_lbl)]
    if items is None:
        out += ["", tx(lang, "pl_unavailable")]
    elif not items:
        out += ["", tx(lang, "nothing")]
    else:
        out.append("")
        for it in items:
            out.append(f"• {esc(opt_label(it, lang))}")
    return "\n".join(out)


def actor_text(person, upcoming, latest, lang="en"):
    dept = person.get("known_for_department") or ""
    out = [tx(lang, "ac_head", n=esc(person.get("name", "")), role=esc(dept))]

    def line(it):
        name = lang_name(it["lang"], lang)
        icon = "🎬" if it["kind"] == "movie" else "📺"
        return (
            f"{icon} <code>{short_date(it['date'])} {it['date'][:4]}</code> {esc(it['title'])}"
            + (f" <i>({name})</i>" if name else "")
        )

    if upcoming:
        out += ["", tx(lang, "ac_up")] + [line(i) for i in upcoming]
    if latest:
        out += ["", tx(lang, "ac_latest")] + [line(i) for i in latest]
    if not upcoming and not latest:
        out += ["", tx(lang, "nothing")]
    return "\n".join(out)
