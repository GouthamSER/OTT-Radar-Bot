"""TMDB API client, TTL cache, search/spell-check, discovery, trending & platforms."""
import asyncio
import datetime
import difflib
import random
import re
import time
import httpx
from ottradar.config import (
    CACHE_MAX,
    CACHE_TTL,
    PLATFORMS,
    PROVIDER_CACHE_TTL,
    TMDB_KEY,
)
from ottradar.storage import alert, short_err
from ottradar.texts import lang_name, today_ist

_client = None
_cache = {}
_cache_hits = 0
_cache_misses = 0

GENRES = {
    ("movie", "en"): {},
    ("movie", "ml"): {},
    ("tv", "en"): {},
    ("tv", "ml"): {},
}
_provider_cache = {}  # kind -> (timestamp, {plat_key: provider_id})


def http():
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=15)
    return _client


async def close_http():
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


def cache_stats():
    return {
        "size": len(_cache),
        "hits": _cache_hits,
        "misses": _cache_misses,
    }


def _prune_cache(now):
    """Evict expired entries first; if still full, drop oldest inserted."""
    expired = [k for k, (ts, _) in _cache.items() if now - ts >= CACHE_TTL]
    for k in expired:
        _cache.pop(k, None)
    while len(_cache) >= CACHE_MAX:
        _cache.pop(next(iter(_cache)))


async def tmdb(path, **params):
    global _cache_hits, _cache_misses
    key = (path, tuple(sorted(params.items())))
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        _cache_hits += 1
        return hit[1]
    _cache_misses += 1
    try:
        r = await http().get(
            f"https://api.themoviedb.org/3{path}",
            params={"api_key": TMDB_KEY, **params},
        )
    except Exception as e:
        asyncio.create_task(alert("tmdb_net", f"TMDB request failed:\n<code>{short_err(e)}</code>"))
        return {}
    if r.status_code in (401, 403):
        asyncio.create_task(alert("tmdb_key", "TMDB rejected the API key. Check <code>TMDB_KEY</code>."))
        return {}
    if r.status_code == 429:
        asyncio.create_task(alert("tmdb_rate", "TMDB rate limit hit (429). Slow down or wait."))
        return {}
    try:
        data = r.json()
    except Exception as e:
        asyncio.create_task(
            alert("tmdb_json", f"TMDB returned invalid JSON ({r.status_code}):\n<code>{short_err(e)}</code>")
        )
        return {}
    if r.status_code == 200 and isinstance(data, dict):
        if len(_cache) >= CACHE_MAX:
            _prune_cache(now)
        _cache[key] = (now, data)
    return data if isinstance(data, dict) else {}


async def ensure_genres(lang="en", kind="movie"):
    kind = "tv" if kind == "tv" else "movie"
    g = GENRES.setdefault((kind, lang), {})
    if not g:
        extra = {"language": "ml-IN"} if lang == "ml" else {}
        data = await tmdb(f"/genre/{kind}/list", **extra)
        for x in data.get("genres", []):
            g[x["id"]] = x["name"]
    return g


async def resolve_platforms(kind="movie"):
    """Dynamically resolve TMDB India watch_provider IDs for our PLATFORMS dict."""
    kind = "tv" if kind == "tv" else "movie"
    now = time.time()
    cached = _provider_cache.get(kind)
    if cached and now - cached[0] < PROVIDER_CACHE_TTL:
        return cached[1]
    data = await tmdb(f"/watch/providers/{kind}", watch_region="IN")
    results = data.get("results", [])
    mapping = {}
    for pkey, info in PLATFORMS.items():
        pid = None
        for kw in info["match"]:
            # exact match first, then substring match
            for row in results:
                pname = (row.get("provider_name") or "").strip().lower()
                if pname == kw:
                    pid = row.get("provider_id")
                    break
            if pid is not None:
                break
            for row in results:
                pname = (row.get("provider_name") or "").strip().lower()
                if kw in pname and "with ads" not in pname:
                    pid = row.get("provider_id")
                    break
            if pid is not None:
                break
        if pid is not None:
            mapping[pkey] = pid
    if mapping:
        _provider_cache[kind] = (now, mapping)
    return mapping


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


# ---------- search + spell check ----------
def norm(x):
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
    """Returns (kind, items). kind: none | one | many | fuzzy."""
    q, year = split_year(raw)
    nq = norm(q)
    if not nq:
        return "none", []
    has_ml = bool(re.search(r"[\u0d00-\u0d7f]", q))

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
        variants = {re.sub(r"(.)\1+", r"\1", nq)}
        for length in (len(nq) - 1, len(nq) - 2, -(-len(nq) * 6 // 10)):
            if length >= 3:
                variants.add(nq[:length].strip())
        variants.discard(nq)
        variants.discard("")
        # Preserve year filter on spell-check fallback!
        jobs = [_search(k, v, year=year, ml=has_ml) for v in variants for k in ("movie", "tv")]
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


# ---------- details & similar ----------
async def get_detail(kind, mid, lang="en"):
    extra = "videos,watch/providers,credits,external_ids," + (
        "release_dates" if kind == "movie" else "content_ratings"
    )
    p = {"append_to_response": extra}
    if lang == "ml":
        p["language"] = "ml-IN"
        p["include_video_language"] = "ml,en,ta,hi,null"
    d = await tmdb(f"/{kind}/{mid}", **p)
    if lang == "ml" and d and not d.get("overview"):
        en_d = await tmdb(f"/{kind}/{mid}")
        d["overview"] = en_d.get("overview", "")
    return d


async def get_similar(kind, mid, limit=8):
    res = (await tmdb(f"/{kind}/{mid}/recommendations")).get("results", [])
    if not res:
        res = (await tmdb(f"/{kind}/{mid}/similar")).get("results", [])
    return [mk(m, kind) for m in res[:limit]]


def clean_providers(lst):
    seen, out = set(), []
    for p in lst:
        n = p.get("provider_name", "").replace(" with Ads", "").strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


# ---------- discover / upcoming / regional / trending / theatres / platforms ----------
def note_platform(note):
    """TMDB digital release 'note' sometimes names the platform (e.g. 'Netflix'). Map to our name."""
    n = (note or "").strip().lower()
    if not n:
        return ""
    for info in PLATFORMS.values():
        for k in info["match"]:
            if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", n):
                return info["name"]
    return ""


def region_platforms(d, limit=2):
    """Platforms that stream the title in other countries (hint only, India not confirmed)."""
    counts = {}
    for cc, row in (d.get("watch/providers", {}).get("results") or {}).items():
        if cc == "IN":
            continue
        for p in row.get("flatrate", []):
            name = note_platform(p.get("provider_name"))
            if name:
                counts[name] = counts.get(name, 0) + 1
    return [n for n, _ in sorted(counts.items(), key=lambda x: -x[1])[:limit]]


def movie_platform_hint(d):
    """(names, source) for a movie without a live India platform. source: note | region | ''."""
    names = []
    for c in d.get("release_dates", {}).get("results", []):
        if c.get("iso_3166_1") == "IN":
            for r in c.get("release_dates", []):
                if r.get("type") == 4:
                    p = note_platform(r.get("note"))
                    if p and p not in names:
                        names.append(p)
    if names:
        return names, "note"
    reg = region_platforms(d)
    return (reg, "region") if reg else ([], "")


async def digital_dates(mid):
    """[(iso_date, platform_from_note_or_'')] sorted by date, India digital releases."""
    rd = await tmdb(f"/movie/{mid}/release_dates")
    out = []
    for c in rd.get("results", []):
        if c["iso_3166_1"] == "IN":
            out += [
                (r["release_date"][:10], note_platform(r.get("note")))
                for r in c["release_dates"]
                if r["type"] == 4
            ]
    return sorted(out)


async def enrich_digital(items, lo, hi):
    """Set it['ott'] = earliest India digital date inside [lo, hi] (iso) or None."""
    if not items:
        return
    all_dates = await asyncio.gather(*[digital_dates(it["id"]) for it in items])
    for it, dates in zip(items, all_dates):
        hit = next(((d, p) for d, p in dates if lo <= d <= hi), None)
        it["ott"] = hit[0] if hit else None
        it["plat"] = hit[1] if hit else ""


async def discover_genre(gid, lang="en", kind="movie"):
    """Discover movies or TV series on OTT in India for a genre."""
    today = today_ist()
    lo = (today - datetime.timedelta(days=30)).isoformat()
    hi = (today + datetime.timedelta(days=30)).isoformat()
    if kind == "tv":
        base = {
            "watch_region": "IN",
            "with_watch_monetization_types": "flatrate",
            "with_genres": gid,
            "sort_by": "popularity.desc",
        }
        jobs = [tmdb("/discover/tv", **base)]
        if lang == "ml":
            jobs.insert(0, tmdb("/discover/tv", with_original_language="ml", **base))
        items, seen = [], set()
        for res in await asyncio.gather(*jobs):
            for m in res.get("results", []):
                if m["id"] not in seen:
                    seen.add(m["id"])
                    items.append(mk(m, "tv"))
        return items[:10]

    base = {
        "region": "IN",
        "with_genres": gid,
        "with_release_type": 4,
        "sort_by": "popularity.desc",
        "release_date.gte": lo,
        "release_date.lte": hi,
    }
    jobs = [tmdb("/discover/movie", **base)]
    if lang == "ml":
        jobs.insert(0, tmdb("/discover/movie", with_original_language="ml", **base))
    items, seen = [], set()
    for res in await asyncio.gather(*jobs):
        for m in res.get("results", []):
            if m["id"] not in seen:
                seen.add(m["id"])
                items.append(mk(m, "movie"))
    # Strictly keep movies that have an actual India digital release date in range
    candidates = items[:20]
    await enrich_digital(candidates, lo, hi)
    filtered = [m for m in candidates if m.get("ott")]
    return (filtered if filtered else candidates)[:10]


async def window_data(lo, hi, n_movies=15, n_shows=10, ml=False, region_lang=None):
    """Movies with India OTT date in [lo, hi] + series premiering on streaming."""
    mbase = {
        "region": "IN",
        "with_release_type": 4,
        "sort_by": "popularity.desc",
        "release_date.gte": lo,
        "release_date.lte": hi,
    }
    tbase = {
        "watch_region": "IN",
        "with_watch_monetization_types": "flatrate",
        "sort_by": "popularity.desc",
        "first_air_date.gte": lo,
        "first_air_date.lte": hi,
    }
    if region_lang:
        mbase["with_original_language"] = region_lang
        tbase["with_original_language"] = region_lang

    jobs = [
        tmdb("/discover/movie", **mbase),
        tmdb("/discover/tv", **tbase),
    ]
    if ml and not region_lang:
        jobs.append(tmdb("/discover/movie", with_original_language="ml", **mbase))
    res = await asyncio.gather(*jobs)

    movies, seen = [], set()
    lists = [res[0].get("results", [])[:n_movies]]
    if ml and not region_lang and len(res) > 2:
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
        d0.isoformat(),
        (d0 + datetime.timedelta(days=days)).isoformat(),
        n_movies=20 if days >= 30 else 15,
        n_shows=12 if days >= 30 else 10,
        ml=(lang == "ml"),
    )


async def regional_data(code, days=7):
    d0 = today_ist()
    return await window_data(
        d0.isoformat(),
        (d0 + datetime.timedelta(days=days)).isoformat(),
        n_movies=15,
        n_shows=10,
        region_lang=code,
    )


async def trending_data(window="week", kind="all", limit=10):
    window = "day" if window == "day" else "week"
    kind = kind if kind in ("movie", "tv", "all") else "all"
    data = await tmdb(f"/trending/{kind}/{window}", region="IN")
    items = []
    for m in data.get("results", []):
        mkind = m.get("media_type") or (kind if kind != "all" else "movie")
        if mkind not in ("movie", "tv"):
            continue
        items.append(mk(m, mkind))
        if len(items) >= limit:
            break
    return items


async def theatres_data(mode="now", lang="en", limit=12):
    """Current or upcoming theatrical releases in India."""
    endpoint = "/movie/now_playing" if mode == "now" else "/movie/upcoming"
    jobs = [tmdb(endpoint, region="IN", page=1)]
    if lang == "ml":
        today = today_ist()
        if mode == "now":
            lo = (today - datetime.timedelta(days=30)).isoformat()
            hi = today.isoformat()
        else:
            lo = (today + datetime.timedelta(days=1)).isoformat()
            hi = (today + datetime.timedelta(days=45)).isoformat()
        jobs.insert(
            0,
            tmdb(
                "/discover/movie",
                region="IN",
                with_release_type="2|3",
                with_original_language="ml",
                sort_by="popularity.desc",
                **{"release_date.gte": lo, "release_date.lte": hi},
            ),
        )
    items, seen = [], set()
    for res in await asyncio.gather(*jobs):
        for m in res.get("results", []):
            if m["id"] not in seen:
                seen.add(m["id"])
                items.append(mk(m, "movie"))
    if mode == "soon":
        today_iso = today_ist().isoformat()
        upcoming_only = [m for m in items if m["date"] and m["date"] >= today_iso]
        if upcoming_only:
            items = sorted(upcoming_only, key=lambda x: x["date"])
    return items[:limit]


async def platform_data(plat_key, kind="movie", lang="en", limit=12):
    """Browse movies or TV series streaming on a given Indian OTT platform."""
    kind = "tv" if kind == "tv" else "movie"
    pmap = await resolve_platforms(kind)
    pid = pmap.get(plat_key)
    if pid is None:
        return None
    params = {
        "watch_region": "IN",
        "with_watch_providers": pid,
        "with_watch_monetization_types": "flatrate",
        "sort_by": "popularity.desc",
    }
    jobs = [tmdb(f"/discover/{kind}", **params)]
    if lang == "ml":
        jobs.insert(0, tmdb(f"/discover/{kind}", with_original_language="ml", **params))
    items, seen = [], set()
    for res in await asyncio.gather(*jobs):
        for m in res.get("results", []):
            if m["id"] not in seen:
                seen.add(m["id"])
                items.append(mk(m, kind))
    return items[:limit]


async def random_pick(kind="movie", plat_key=None, gid=None, rlang=None):
    """One random popular title streaming (flatrate) in India. Optional platform/genre/language filter."""
    kind = "tv" if kind == "tv" else "movie"
    params = {
        "watch_region": "IN",
        "with_watch_monetization_types": "flatrate",
        "sort_by": "popularity.desc",
        "vote_count.gte": 100,
    }
    if plat_key:
        pid = (await resolve_platforms(kind)).get(plat_key)
        if pid is None:
            return None
        params["with_watch_providers"] = pid
    if gid:
        params["with_genres"] = gid
    if rlang:
        params["with_original_language"] = rlang
    for attempt_params in (params, {k: v for k, v in params.items() if k != "vote_count.gte"}):
        first = await tmdb(f"/discover/{kind}", page=1, **attempt_params)
        total = max(1, min(int(first.get("total_pages") or 1), 5))
        page = random.randint(1, total)
        data = first if page == 1 else await tmdb(f"/discover/{kind}", page=page, **attempt_params)
        res = data.get("results") or first.get("results") or []
        if res:
            return mk(random.choice(res), kind)
    return None


_NOT_ACTING = {10767, 10763, 10764}  # talk, news, reality


async def actor_data(name, limit=8):
    """Returns (person_dict | None, upcoming_items, latest_items). Works for actors and directors."""
    res = (await tmdb("/search/person", query=name)).get("results", [])
    if not res:
        return None, [], []
    person = max(res[:5], key=lambda p: (score_name(name, p.get("name", "")), p.get("popularity", 0)))
    cred = await tmdb(f"/person/{person['id']}/combined_credits")
    if person.get("known_for_department") == "Directing":
        rows = [c for c in cred.get("crew", []) if c.get("job") == "Director"]
    else:
        rows = [
            c for c in cred.get("cast", [])
            if "self" not in (c.get("character") or "").lower()
            and not (set(c.get("genre_ids") or []) & _NOT_ACTING)
        ]
    seen, items = set(), []
    for c in rows:
        mkind = c.get("media_type")
        if mkind not in ("movie", "tv") or (mkind, c["id"]) in seen:
            continue
        it = mk(c, mkind)
        if not it["date"] or not it["title"]:
            continue
        seen.add((mkind, c["id"]))
        items.append(it)
    today = today_ist().isoformat()
    upcoming = sorted((i for i in items if i["date"] >= today), key=lambda x: x["date"])[:limit]
    latest = sorted((i for i in items if i["date"] < today), key=lambda x: x["date"], reverse=True)[:limit]
    return person, upcoming, latest


def score_name(q, name):
    return difflib.SequenceMatcher(None, norm(q), norm(name)).ratio()
