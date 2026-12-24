"""Pyrogram command, callback, and inline query handlers."""
import asyncio
import datetime
import re
import time
from pyrogram import StopPropagation, filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.errors import FloodWait, MessageNotModified, QueryIdInvalid
from pyrogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
)
from ottradar.cards import (
    actor_text,
    build_card,
    choice_markup,
    order_items,
    platform_text,
    regional_text,
    send_card,
    theatres_text,
    trending_text,
    upcoming_text,
)
from ottradar.config import (
    ADMINS,
    ALL_CMDS,
    DELETE_AFTER,
    DELETE_CYCLE,
    FEED_TARGET,
    GENRE_EMOJI,
    MENU_CMDS,
    PLATFORMS,
    PUBLIC_WATCHLIST,
    RATE_LIMIT,
    REGIONAL,
    REGIONAL_CMD_MAP,
    START_TIME,
    is_admin,
)
from ottradar.guard import ban, banned_set, is_banned, should_warn, throttle, unban
from ottradar.loops import feed_once
from ottradar.storage import (
    GROUPS,
    META,
    PREFS,
    USERS,
    WATCH,
    gcfg,
    get_lang,
    save_group,
    save_watch,
    set_lang,
    storage_name,
    track_user,
)
from ottradar.texts import (
    esc,
    fmt_date,
    fmt_uptime,
    lang_name,
    short_date,
    today_ist,
    tx,
)
from ottradar.tmdb import (
    _search,
    actor_data,
    cache_stats,
    cbdata,
    discover_genre,
    enrich_digital,
    ensure_genres,
    find_titles,
    get_detail,
    get_similar,
    opt_label,
    platform_data,
    random_pick,
    regional_data,
    score,
    theatres_data,
    trending_data,
    upcoming_data,
)
from ottradar.watch import add_watch, can_watch, ott_state, watch_view


def is_private(msg):
    return msg.chat.type == ChatType.PRIVATE


async def safe_edit(message, text, reply_markup=None):
    try:
        return await message.edit_text(text, reply_markup=reply_markup)
    except MessageNotModified:
        return message
    except Exception:
        return message


async def auto_delete(*msgs):
    if not msgs:
        return
    delay = DELETE_AFTER
    try:
        delay = gcfg(msgs[0].chat.id)["delete"]
    except Exception:
        pass
    if not delay:
        return
    await asyncio.sleep(delay)
    for m in msgs:
        try:
            await m.delete()
        except Exception:
            pass


def welcome_text(name, admin=False, lang="en", uid=0):
    watch_line = tx(lang, "watch_hint") if can_watch(uid) else ""
    extra = tx(lang, "admin_extra") if admin else ""
    return tx(lang, "welcome", name=esc(name), watch_line=watch_line, extra=extra)


async def genre_keyboard(lang="en", gkind="movie", uid=0):
    """Clean main menu: 4 short rows. Genres and regional lists live in sub-menus."""
    rows = [
        [
            InlineKeyboardButton(tx(lang, "btn_up"), callback_data="up:7"),
            InlineKeyboardButton(tx(lang, "btn_trending"), callback_data="tr:week:all"),
        ],
        [
            InlineKeyboardButton(tx(lang, "btn_theatres"), callback_data="th:now"),
            InlineKeyboardButton(tx(lang, "btn_platforms"), callback_data="pl:menu"),
        ],
        [
            InlineKeyboardButton(tx(lang, "btn_genres"), callback_data="gk:movie"),
            InlineKeyboardButton(tx(lang, "btn_regional"), callback_data="rgm"),
        ],
    ]
    last = [InlineKeyboardButton(tx(lang, "btn_random"), callback_data="rnd:m:-:0:-")]
    if can_watch(uid):
        last.insert(0, InlineKeyboardButton(tx(lang, "btn_watchlist"), callback_data="wl"))
    rows.append(last)
    rows.append([InlineKeyboardButton(tx(lang, "btn_lang"), callback_data="lang")])
    return InlineKeyboardMarkup(rows)


async def genre_menu(lang="en", gkind="movie"):
    genres = await ensure_genres(lang, gkind)
    btns = [
        InlineKeyboardButton(
            f"{GENRE_EMOJI.get(gid, '🎞')} {name}",
            callback_data=f"g:{gkind[0]}:{gid}",
        )
        for gid, name in genres.items()
    ]
    mv_lbl = ("• " if gkind == "movie" else "") + tx(lang, "btn_movies")
    tv_lbl = ("• " if gkind == "tv" else "") + tx(lang, "btn_series")
    rows = [
        [
            InlineKeyboardButton(mv_lbl, callback_data="gk:movie"),
            InlineKeyboardButton(tv_lbl, callback_data="gk:tv"),
        ]
    ]
    rows += [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
    return InlineKeyboardMarkup(rows)


def regional_menu(lang="en"):
    reg_btns = [
        InlineKeyboardButton(f"{emo} {lang_name(code, lang)}", callback_data=f"rg:{code}")
        for code, emo in REGIONAL.items()
    ]
    rows = [reg_btns[i : i + 2] for i in range(0, len(reg_btns), 2)]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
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


def upcoming_markup(items, days, lang):
    tabs = [
        InlineKeyboardButton(
            ("• " if days == d else "") + tx(lang, k),
            callback_data=f"up:{d}",
        )
        for d, k in ((0, "tab_today"), (7, "tab_week"), (30, "tab_month"))
    ]
    rows = [tabs]
    rows += [
        [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
        for it in items[:10]
    ]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
    return InlineKeyboardMarkup(rows)


def trending_markup(items, window, kind, lang):
    w_row = [
        InlineKeyboardButton(
            ("• " if window == w else "") + tx(lang, k),
            callback_data=f"tr:{w}:{kind}",
        )
        for w, k in (("day", "btn_day"), ("week", "btn_week"))
    ]
    k_row = [
        InlineKeyboardButton(
            ("• " if kind == kd else "") + tx(lang, kl),
            callback_data=f"tr:{window}:{kd}",
        )
        for kd, kl in (("all", "btn_all"), ("movie", "btn_movies"), ("tv", "btn_series"))
    ]
    rows = [w_row, k_row]
    rows += [
        [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
        for it in items[:10]
    ]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
    return InlineKeyboardMarkup(rows)


def theatres_markup(items, mode, lang):
    t_row = [
        InlineKeyboardButton(
            ("• " if mode == m else "") + tx(lang, k),
            callback_data=f"th:{m}",
        )
        for m, k in (("now", "btn_now"), ("soon", "btn_soon_th"))
    ]
    rows = [t_row]
    rows += [
        [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
        for it in items[:10]
    ]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
    return InlineKeyboardMarkup(rows)


def platforms_menu_markup(lang):
    btns = [
        InlineKeyboardButton(
            f"{info['emoji']} {info['name']}", callback_data=f"pl:{key}:movie"
        )
        for key, info in PLATFORMS.items()
    ]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
    return InlineKeyboardMarkup(rows)


def platform_list_markup(plat_key, kind, items, lang):
    k_row = [
        InlineKeyboardButton(
            ("• " if kind == kd else "") + tx(lang, kl),
            callback_data=f"pl:{plat_key}:{kd}",
        )
        for kd, kl in (("movie", "btn_movies"), ("tv", "btn_series"))
    ]
    rows = [k_row]
    if items:
        rows += [
            [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
            for it in items[:10]
        ]
    rows.append([InlineKeyboardButton(tx(lang, "btn_back_plats"), callback_data="pl:menu")])
    return InlineKeyboardMarkup(rows)


def short_status(d, kind, lang="en"):
    st = ott_state(d, kind)
    if st["state"] == "live":
        return tx(lang, "in_live", x=", ".join(st["platforms"]))
    if st["state"] == "rent":
        return tx(lang, "in_rent", x=", ".join(st["platforms"]))
    if st["date"]:
        if st["date"] > today_ist().isoformat():
            return tx(lang, "in_date", d=short_date(st["date"]))
        return tx(lang, "in_rel", d=short_date(st["date"]))
    return tx(lang, "in_none_ott")


def resolve_platform_arg(arg):
    q = (arg or "").strip().lower()
    if not q:
        return None
    if q in PLATFORMS:
        return q
    for key, info in PLATFORMS.items():
        if q == info["name"].lower() or any(q in m for m in info["match"]):
            return key
    return None


_KIND_WORDS = {"series": "tv", "tv": "tv", "show": "tv", "shows": "tv",
               "movie": "movie", "movies": "movie", "film": "movie", "films": "movie"}


async def parse_random_args(words):
    """['thriller','malayalam','netflix'] -> (kind, plat_key, genre_id, lang_code) or None if unknown words."""
    kind, rlang, rest = "movie", None, []
    for w in words:
        lw = w.lower()
        if lw in _KIND_WORDS:
            kind = _KIND_WORDS[lw]
        elif lw in REGIONAL_CMD_MAP:
            rlang = REGIONAL_CMD_MAP[lw]
        elif lw in REGIONAL:
            rlang = lw
        else:
            rest.append(lw)
    plat = gid = None
    if rest:
        genres = await ensure_genres("en", kind)

        def find_genre(txt):
            for i, n in genres.items():
                if n.lower() == txt:
                    return i
            if len(txt) >= 3:
                for i, n in genres.items():
                    if n.lower().startswith(txt):
                        return i
            return None

        found = False
        for split in range(len(rest) + 1):
            a, b = " ".join(rest[:split]), " ".join(rest[split:])
            for pt, gt in ((a, b), (b, a)):
                p = resolve_platform_arg(pt) if pt else None
                g = find_genre(gt) if gt else None
                if (not pt or p) and (not gt or g) and (p or g):
                    plat, gid, found = p, g, True
                    break
            if found:
                break
        if not found:
            return None
    return kind, plat, gid or 0, rlang


def build_command_lists(lang="en"):
    """Build scoped Telegram BotCommand lists for private, group, and admin chats."""
    if lang == "ml":
        desc = {
            "start": "OTT Radar മെനു തുറക്കൂ",
            "upcoming": "OTT റിലീസുകൾ (ഇന്ന് / ആഴ്ച / മാസം)",
            "trending": "ഇന്ത്യയിൽ ട്രെൻഡിംഗ്",
            "theatres": "തിയേറ്ററുകളിൽ & വരാനിരിക്കുന്നവ",
            "platform": "OTT ആപ്പ് അനുസരിച്ച് തിരയൂ",
            "genre": "വിഭാഗം അനുസരിച്ച് തിരയൂ",
            "ott": "സിനിമ / സീരീസ് OTT സ്റ്റാറ്റസ്",
            "malayalam": "ഈ ആഴ്ച മലയാളം OTT",
            "tamil": "ഈ ആഴ്ച തമിഴ് OTT",
            "hindi": "ഈ ആഴ്ച ഹിന്ദി OTT",
            "telugu": "ഈ ആഴ്ച തെലുങ്ക് OTT",
            "kannada": "ഈ ആഴ്ച കന്നഡ OTT",
            "notify": "OTT-യിൽ വരുമ്പോൾ അറിയിക്കൂ",
            "watchlist": "നിങ്ങളുടെ വാച്ച്‌ലിസ്റ്റ് കാണൂ",
            "lang": "ഭാഷ മാറ്റൂ (English / മലയാളം)",
            "settings": "ഗ്രൂപ്പ് സെറ്റിംഗ്സ് (അഡ്മിൻ)",
            "help": "സഹായവും കമാൻഡുകളും",
            "random": "റാൻഡം സിനിമ / സീരീസ് നിർദ്ദേശം",
            "actor": "നടൻ / സംവിധായകന്റെ സിനിമകൾ",
            "ban": "ഉപയോക്താവിനെ ബാൻ ചെയ്യൂ (അഡ്മിൻ)",
            "unban": "ബാൻ നീക്കൂ (അഡ്മിൻ)",
            "banlist": "ബാൻ ലിസ്റ്റ് (അഡ്മിൻ)",
            "feednow": "ഇന്നത്തെ ഫീഡ് പോസ്റ്റ് ചെയ്യൂ (അഡ്മിൻ)",
            "stats": "ബോട്ട് സ്റ്റാറ്റ്സ് (അഡ്മിൻ)",
            "broadcast": "എല്ലാവർക്കും സന്ദേശം അയക്കൂ (അഡ്മിൻ)",
        }
    else:
        desc = {
            "start": "Open OTT Radar menu",
            "upcoming": "OTT releases (today / week / month)",
            "trending": "Trending movies & series in India",
            "theatres": "In theatres & coming soon",
            "platform": "Browse by OTT platform",
            "genre": "Browse genres (movies & series)",
            "ott": "Check movie or series OTT status",
            "malayalam": "Malayalam OTT this week",
            "tamil": "Tamil OTT this week",
            "hindi": "Hindi OTT this week",
            "telugu": "Telugu OTT this week",
            "kannada": "Kannada OTT this week",
            "notify": "Get alerted when a title hits OTT",
            "watchlist": "View & manage your watchlist",
            "lang": "Switch language (English / Malayalam)",
            "settings": "Group settings (admins only)",
            "help": "Show help & commands",
            "random": "Random movie / series pick",
            "actor": "Filmography of an actor or director",
            "ban": "Ban a user (admin)",
            "unban": "Unban a user (admin)",
            "banlist": "List banned users (admin)",
            "feednow": "Post daily channel feed now (admin)",
            "stats": "Bot stats & cache health (admin)",
            "broadcast": "Broadcast message to users (admin)",
        }

    def cmds(names):
        return [BotCommand(n, desc[n]) for n in names]

    private_names = [
        "start", "upcoming", "trending", "theatres", "platform", "genre",
        "random", "actor",
        "malayalam", "tamil", "hindi", "telugu", "kannada",
    ]
    if PUBLIC_WATCHLIST:
        private_names += ["notify", "watchlist"]
    private_names += ["lang", "help"]

    group_names = [
        "ott", "upcoming", "trending", "theatres", "platform", "genre",
        "random", "actor",
        "malayalam", "tamil", "hindi", "telugu", "kannada",
        "settings", "help",
    ]

    admin_names = [
        "start", "upcoming", "trending", "theatres", "platform", "genre",
        "malayalam", "tamil", "hindi", "telugu", "kannada",
        "random", "actor",
        "notify", "watchlist", "lang", "feednow", "stats", "broadcast",
        "ban", "unban", "banlist", "help",
    ]

    return cmds(private_names), cmds(group_names), cmds(admin_names)


async def register_bot_commands(app):
    """Automatically register all bot commands via Telegram setMyCommands (no manual BotFather)."""
    try:
        priv_en, grp_en, adm_en = build_command_lists("en")
        await app.set_bot_commands(priv_en, scope=BotCommandScopeDefault())
        await app.set_bot_commands(priv_en, scope=BotCommandScopeAllPrivateChats())
        await app.set_bot_commands(grp_en, scope=BotCommandScopeAllGroupChats())

        # Localized Malayalam command descriptions for Telegram apps set to ML
        priv_ml, grp_ml, _ = build_command_lists("ml")
        await app.set_bot_commands(priv_ml, scope=BotCommandScopeDefault(), language_code="ml")
        await app.set_bot_commands(priv_ml, scope=BotCommandScopeAllPrivateChats(), language_code="ml")
        await app.set_bot_commands(grp_ml, scope=BotCommandScopeAllGroupChats(), language_code="ml")

        for uid in ADMINS:
            try:
                await app.set_bot_commands(adm_en, scope=BotCommandScopeChat(uid))
            except Exception as e:
                print(f"Skipping admin commands for {uid}: {e}")
        print("Bot commands registered automatically")
    except Exception as e:
        print("set_bot_commands failed:", e)


def register_handlers(app, get_bot_user):
    async def is_group_admin(chat_id, user):
        if not user:
            return False
        if is_admin(user.id):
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
        await safe_edit(q.message, text, reply_markup=markup)

    # ---------- flood control & bans (runs before every other handler) ----------
    @app.on_message(
        filters.incoming & (filters.private | filters.command(ALL_CMDS)), group=-1
    )
    async def guard_msg(_, msg):
        u = msg.from_user
        if not u or is_admin(u.id):
            return
        if is_banned(u.id):
            raise StopPropagation
        wait = throttle(u.id)
        if wait:
            if is_private(msg) and should_warn(u.id):
                try:
                    await msg.reply_text(tx(get_lang(u.id), "rl_slow", n=wait))
                except Exception:
                    pass
            raise StopPropagation

    @app.on_callback_query(group=-1)
    async def guard_cb(_, q):
        u = q.from_user
        if not u or is_admin(u.id):
            return
        if is_banned(u.id):
            await q.answer()
            raise StopPropagation
        wait = throttle(u.id, "cb", limit=RATE_LIMIT * 2, window=10)
        if wait:
            await q.answer(tx(get_lang(u.id), "rl_slow_short", n=wait))
            raise StopPropagation

    @app.on_inline_query(group=-1)
    async def guard_inline(_, q):
        u = q.from_user
        if not u or is_admin(u.id):
            return
        if is_banned(u.id):
            await q.answer([], cache_time=60, is_personal=True)
            raise StopPropagation
        if throttle(u.id, "inl", limit=RATE_LIMIT * 3, window=10):
            await q.answer([], cache_time=2, is_personal=True)
            raise StopPropagation

    async def chat_ctx(msg):
        """(private, lang) or None when the bot is switched off in this group."""
        if is_private(msg):
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
            return True, (get_lang(msg.from_user.id) if msg.from_user else "en")
        cfg = gcfg(msg.chat.id)
        return None if not cfg["on"] else (False, cfg["lang"])

    async def send_random(target, kind, plat, gid, rlang, lang, uid, private):
        it = await random_pick(kind, plat, gid or None, rlang)
        if not it:
            return [await target.reply_text(tx(lang, "rnd_none"))]
        extra = None
        if private:
            extra = [[InlineKeyboardButton(
                tx(lang, "rnd_btn"),
                callback_data=f"rnd:{kind[0]}:{plat or '-'}:{gid or 0}:{rlang or '-'}",
            )]]
        return await send_card(
            target, it["kind"], it["id"], buttons=private,
            notify_btn=private and can_watch(uid), lang=lang,
            prefix=tx(lang, "rnd_head"), extra_rows=extra,
        )

    @app.on_message(filters.command("random"))
    async def random_cmd(_, msg):
        c = await chat_ctx(msg)
        if not c:
            return
        private, lang = c
        parsed = await parse_random_args(msg.command[1:])
        if not parsed:
            r = await msg.reply_text(tx(lang, "rnd_bad"))
            return None if private else asyncio.create_task(auto_delete(r, msg))
        kind, plat, gid, rlang = parsed
        uid = msg.from_user.id if msg.from_user else 0
        sent = await send_random(msg, kind, plat, gid, rlang, lang, uid, private)
        if not private:
            asyncio.create_task(auto_delete(*sent, msg))

    @app.on_message(filters.command("actor"))
    async def actor_cmd(_, msg):
        c = await chat_ctx(msg)
        if not c:
            return
        private, lang = c
        name = " ".join(msg.command[1:]).strip()
        if not name:
            r = await msg.reply_text(tx(lang, "ac_usage"))
            return None if private else asyncio.create_task(auto_delete(r, msg))
        status = await msg.reply_text(tx(lang, "searching"))
        person, upcoming, latest = await actor_data(name)
        if not person:
            await safe_edit(status, tx(lang, "ac_not_found", q=esc(name)))
        else:
            text = actor_text(person, upcoming, latest, lang)
            markup = None
            if private:
                rows = [
                    [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
                    for it in (upcoming + latest)[:10]
                ]
                rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
                markup = InlineKeyboardMarkup(rows)
            await safe_edit(status, text, reply_markup=markup)
        if not private:
            asyncio.create_task(auto_delete(status, msg))

    # ---------- admin: ban / unban / banlist ----------
    def parse_uid(msg):
        arg = msg.command[1] if len(msg.command) > 1 else ""
        return int(arg) if re.fullmatch(r"\d{4,}", arg) else None

    @app.on_message(filters.private & filters.command("ban"))
    async def ban_cmd(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "admin_only"))
        target = parse_uid(msg)
        if not target:
            return await msg.reply_text(tx(lang, "ban_usage"))
        ok = await ban(target)
        await msg.reply_text(tx(lang, "ban_done" if ok else "ban_already", uid=target))

    @app.on_message(filters.private & filters.command("unban"))
    async def unban_cmd(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "admin_only"))
        target = parse_uid(msg)
        if not target:
            return await msg.reply_text(tx(lang, "ban_usage"))
        ok = await unban(target)
        await msg.reply_text(tx(lang, "unban_done" if ok else "unban_not", uid=target))

    @app.on_message(filters.private & filters.command("banlist"))
    async def banlist_cmd(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "admin_only"))
        ids = sorted(banned_set())
        if not ids:
            return await msg.reply_text(tx(lang, "banlist_empty"))
        lines = [
            f"• <code>{i}</code> {esc((USERS.get(str(i)) or {}).get('name', ''))}" for i in ids
        ]
        await msg.reply_text(tx(lang, "banlist_head", n=len(ids)) + "\n" + "\n".join(lines))

    # ---------- PM menu & search ----------
    @app.on_message(filters.private & filters.command(MENU_CMDS))
    async def pm_menu(_, msg):
        u = msg.from_user
        uid = u.id if u else 0
        if u:
            await track_user(u.id, u.first_name or "")
        lang = get_lang(uid)
        await msg.reply_text(
            welcome_text(u.first_name if u else "there", bool(u and is_admin(uid)), lang, uid),
            reply_markup=await genre_keyboard(lang, uid=uid),
        )

    @app.on_message(filters.private & filters.command("lang"))
    async def lang_cmd(_, msg):
        if msg.from_user:
            await track_user(msg.from_user.id, msg.from_user.first_name or "")
        await msg.reply_text(tx("en", "lang_pick"), reply_markup=lang_markup())

    @app.on_message(filters.private & filters.command("ott"))
    async def pm_ott(_, msg):
        u = msg.from_user
        uid = u.id if u else 0
        if u:
            await track_user(u.id, u.first_name or "")
        lang = get_lang(uid)
        text = " ".join(msg.command[1:]).strip()
        if not text:
            return await msg.reply_text(tx(lang, "ott_usage"))
        await _pm_search(msg, uid, lang, text)

    @app.on_message(filters.private & filters.text & ~filters.command(ALL_CMDS))
    async def pm_name(_, msg):
        raw = (msg.text or "").strip()
        if not raw or raw.startswith("/"):
            return
        u = msg.from_user
        uid = u.id if u else 0
        if u:
            await track_user(u.id, u.first_name or "")
        await _pm_search(msg, uid, get_lang(uid), raw)

    async def _pm_search(msg, uid, lang, text):
        status = await msg.reply_text(tx(lang, "searching"))
        kind, items = await find_titles(text)
        if kind == "none":
            return await safe_edit(status, tx(lang, "not_found", q=esc(text)))
        if kind == "one":
            await send_card(
                msg, items[0]["kind"], items[0]["id"],
                buttons=True, notify_btn=can_watch(uid), lang=lang,
            )
            try:
                await status.delete()
            except Exception:
                pass
            return
        head = (
            tx(lang, "matches", n=len(items), q=esc(text))
            if kind == "many"
            else tx(lang, "fuzzy", q=esc(text))
        )
        await safe_edit(status, head, reply_markup=choice_markup(items, lang=lang))

    # ---------- callbacks ----------
    @app.on_callback_query()
    async def cb(_, q):
        data = q.data or ""
        if q.message is None:  # button tapped on an inline-mode message
            return await q.answer(tx(get_lang(q.from_user.id), "in_cb_pm"), show_alert=True)
        if data.startswith("gs:"):
            return await group_settings_cb(q)
        if q.message.chat.type != ChatType.PRIVATE:
            return await q.answer()
        uid = q.from_user.id
        lang = get_lang(uid)

        # --- watchlist / notify ---
        if data[:3] in ("nm:", "nt:"):
            if not can_watch(uid):
                return await q.answer(tx(lang, "admin_only_short"), show_alert=True)
            kind = "movie" if data[1] == "m" else "tv"
            return await q.answer(await add_watch(uid, kind, int(data[3:])), show_alert=True)

        if data.startswith("rm:"):
            if not can_watch(uid):
                return await q.answer(tx(lang, "admin_only_short"), show_alert=True)
            _, c, mid = data.split(":")
            wkey = f"{uid}:{'movie' if c == 'm' else 'tv'}:{mid}"
            WATCH.pop(wkey, None)
            await save_watch(wkey)
            await q.answer(tx(lang, "removed_short"))
            text, markup = watch_view(uid)
            return await safe_edit(q.message, text, reply_markup=markup)

        if data == "wl":
            if not can_watch(uid):
                return await q.answer(tx(lang, "admin_only_short"), show_alert=True)
            await q.answer()
            text, markup = watch_view(uid)
            rows = list(markup.inline_keyboard) if markup else []
            rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
            return await safe_edit(q.message, text, reply_markup=InlineKeyboardMarkup(rows))

        # --- language ---
        if data == "lang":
            await q.answer()
            return await safe_edit(q.message, tx("en", "lang_pick"), reply_markup=lang_markup())

        if data.startswith("l:"):
            new = "ml" if data == "l:ml" else "en"
            await set_lang(uid, new)
            await q.answer(tx(new, "lang_set"))
            return await safe_edit(
                q.message,
                welcome_text(q.from_user.first_name, is_admin(uid), new, uid),
                reply_markup=await genre_keyboard(new, uid=uid),
            )

        await q.answer(tx(lang, "loading") if data[:2] in ("m:", "t:") else None)

        if data == "back":
            await safe_edit(
                q.message,
                welcome_text(q.from_user.first_name, is_admin(uid), lang, uid),
                reply_markup=await genre_keyboard(lang, uid=uid),
            )

        elif data.startswith("gk:"):
            gkind = "tv" if data == "gk:tv" else "movie"
            await safe_edit(
                q.message, tx(lang, "gm_pick"), reply_markup=await genre_menu(lang, gkind)
            )

        elif data == "rgm":
            await safe_edit(q.message, tx(lang, "rgm_pick"), reply_markup=regional_menu(lang))

        elif data == "up" or data.startswith("up:"):
            raw_days = data.split(":")[1] if ":" in data else "7"
            days = int(raw_days) if raw_days in ("0", "7", "30") else 7
            movies, shows = await upcoming_data(days=days, lang=lang)
            items = order_items(movies, shows, lang)
            await safe_edit(
                q.message,
                upcoming_text(movies, shows, days=days, lang=lang),
                reply_markup=upcoming_markup(items, days, lang),
            )

        elif data.startswith("rg:"):
            code = data[3:]
            if code not in REGIONAL:
                return
            movies, shows = await regional_data(code)
            rows = [
                [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
                for it in (movies + shows)[:10]
            ]
            rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
            await safe_edit(
                q.message,
                regional_text(movies, shows, code, lang),
                reply_markup=InlineKeyboardMarkup(rows),
            )

        elif data.startswith("tr:"):
            _, window, kind = data.split(":")
            items = await trending_data(window=window, kind=kind)
            await safe_edit(
                q.message,
                trending_text(items, window=window, lang=lang),
                reply_markup=trending_markup(items, window, kind, lang),
            )

        elif data.startswith("th:"):
            mode = data[3:]
            items = await theatres_data(mode=mode, lang=lang)
            await safe_edit(
                q.message,
                theatres_text(items, mode=mode, lang=lang),
                reply_markup=theatres_markup(items, mode, lang),
            )

        elif data == "pl:menu":
            await safe_edit(
                q.message,
                tx(lang, "pl_pick"),
                reply_markup=platforms_menu_markup(lang),
            )

        elif data.startswith("pl:"):
            _, pkey, pkind = data.split(":")
            if pkey not in PLATFORMS:
                return
            items = await platform_data(pkey, kind=pkind, lang=lang)
            await safe_edit(
                q.message,
                platform_text(pkey, items, kind=pkind, lang=lang),
                reply_markup=platform_list_markup(pkey, pkind, items, lang),
            )

        elif data.startswith("rnd:"):
            try:
                _, k, plat, gid, rl = data.split(":")
                kind = "tv" if k == "t" else "movie"
                await send_random(
                    q.message, kind, None if plat == "-" else plat, int(gid),
                    None if rl == "-" else rl, lang, uid, True,
                )
            except ValueError:
                pass

        elif data.startswith("sim:"):
            _, c, mid = data.split(":")
            kind = "movie" if c == "m" else "tv"
            mid_i = int(mid)
            d, items = await asyncio.gather(
                get_detail(kind, mid_i, lang), get_similar(kind, mid_i)
            )
            title = esc(d.get("title") or d.get("name") or "")
            head = tx(lang, "sim_title", t=title)
            if not items:
                return await q.message.reply_text(head + "\n\n" + tx(lang, "sim_empty"))
            rows = [
                [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
                for it in items
            ]
            await q.message.reply_text(
                head + "\n" + tx(lang, "tap"),
                reply_markup=InlineKeyboardMarkup(rows),
            )

        elif data.startswith("g:"):
            parts = data.split(":")
            if len(parts) == 3:
                gkind = "tv" if parts[1] == "t" else "movie"
                gid = int(parts[2])
            else:
                gkind = "movie"
                gid = int(parts[1])
            genres = await ensure_genres(lang, gkind)
            items = await discover_genre(gid, lang, kind=gkind)
            rows = [
                [InlineKeyboardButton(opt_label(it, lang), callback_data=cbdata(it))]
                for it in items
            ]
            rows.append([InlineKeyboardButton(tx(lang, "btn_back_genres"), callback_data=f"gk:{gkind}")])
            kind_lbl = tx(lang, "kind_tv") if gkind == "tv" else tx(lang, "kind_movies")
            text = tx(
                lang,
                "genre_head",
                e=GENRE_EMOJI.get(gid, "🎞"),
                g=esc(genres.get(gid, "")),
                kind_lbl=kind_lbl,
            ) + (tx(lang, "tap") if items else tx(lang, "nothing"))
            await safe_edit(q.message, text, reply_markup=InlineKeyboardMarkup(rows))

        elif data[:2] in ("m:", "t:"):
            kind = "movie" if data[0] == "m" else "tv"
            await send_card(
                q.message, kind, int(data[2:]),
                buttons=True, notify_btn=can_watch(uid), lang=lang,
            )

    # ---------- /upcoming ----------
    @app.on_message(filters.command("upcoming"))
    async def upcoming_cmd(_, msg):
        private = is_private(msg)
        if private:
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
            lang = get_lang(msg.from_user.id) if msg.from_user else "en"
        else:
            cfg = gcfg(msg.chat.id)
            if not cfg["on"]:
                return
            lang = cfg["lang"]
        status = await msg.reply_text(tx(lang, "up_checking"))
        movies, shows = await upcoming_data(days=7, lang=lang)
        text = upcoming_text(movies, shows, days=7, lang=lang)
        if private:
            items = order_items(movies, shows, lang)
            await safe_edit(status, text, reply_markup=upcoming_markup(items, 7, lang))
        else:
            await safe_edit(status, text)
            asyncio.create_task(auto_delete(status, msg))

    # ---------- /malayalam /tamil /hindi /telugu /kannada ----------
    @app.on_message(filters.command(list(REGIONAL_CMD_MAP.keys())))
    async def regional_cmd(_, msg):
        cmd = msg.command[0].lower()
        code = REGIONAL_CMD_MAP[cmd]
        private = is_private(msg)
        if private:
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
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
            rows.append([InlineKeyboardButton(tx(lang, "btn_back"), callback_data="back")])
            await safe_edit(status, text, reply_markup=InlineKeyboardMarkup(rows))
        else:
            await safe_edit(status, text)
            asyncio.create_task(auto_delete(status, msg))

    # ---------- /trending ----------
    @app.on_message(filters.command("trending"))
    async def trending_cmd(_, msg):
        private = is_private(msg)
        if private:
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
            lang = get_lang(msg.from_user.id) if msg.from_user else "en"
        else:
            cfg = gcfg(msg.chat.id)
            if not cfg["on"]:
                return
            lang = cfg["lang"]
        items = await trending_data(window="week", kind="all")
        text = trending_text(items, window="week", lang=lang)
        if private:
            await msg.reply_text(text, reply_markup=trending_markup(items, "week", "all", lang))
        else:
            reply = await msg.reply_text(text)
            asyncio.create_task(auto_delete(reply, msg))

    # ---------- /theatres ----------
    @app.on_message(filters.command("theatres"))
    async def theatres_cmd(_, msg):
        private = is_private(msg)
        if private:
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
            lang = get_lang(msg.from_user.id) if msg.from_user else "en"
        else:
            cfg = gcfg(msg.chat.id)
            if not cfg["on"]:
                return
            lang = cfg["lang"]
        items = await theatres_data(mode="now", lang=lang)
        text = theatres_text(items, mode="now", lang=lang)
        if private:
            await msg.reply_text(text, reply_markup=theatres_markup(items, "now", lang))
        else:
            reply = await msg.reply_text(text)
            asyncio.create_task(auto_delete(reply, msg))

    # ---------- /platform ----------
    @app.on_message(filters.command("platform"))
    async def platform_cmd(_, msg):
        private = is_private(msg)
        if private:
            if msg.from_user:
                await track_user(msg.from_user.id, msg.from_user.first_name or "")
            lang = get_lang(msg.from_user.id) if msg.from_user else "en"
        else:
            cfg = gcfg(msg.chat.id)
            if not cfg["on"]:
                return
            lang = cfg["lang"]
        arg = " ".join(msg.command[1:]).strip()
        pkey = resolve_platform_arg(arg)
        if not pkey:
            if private:
                return await msg.reply_text(
                    tx(lang, "pl_pick"), reply_markup=platforms_menu_markup(lang)
                )
            plist = ", ".join(sorted(PLATFORMS.keys()))
            reply = await msg.reply_text(tx(lang, "pl_usage", list=plist))
            return asyncio.create_task(auto_delete(reply, msg))
        items = await platform_data(pkey, kind="movie", lang=lang)
        text = platform_text(pkey, items, kind="movie", lang=lang)
        if private:
            await msg.reply_text(
                text, reply_markup=platform_list_markup(pkey, "movie", items, lang)
            )
        else:
            reply = await msg.reply_text(text)
            asyncio.create_task(auto_delete(reply, msg))

    # ---------- group settings ----------
    @app.on_message(filters.group & filters.command("settings"))
    async def settings_cmd(_, msg):
        anon = bool(msg.sender_chat and msg.sender_chat.id == msg.chat.id)
        if not (anon or await is_group_admin(msg.chat.id, msg.from_user)):
            r = await msg.reply_text(tx(gcfg(msg.chat.id)["lang"], "gs_admin_only"))
            return asyncio.create_task(auto_delete(r, msg))
        text, markup = settings_view(msg.chat.id)
        await msg.reply_text(text, reply_markup=markup)

    @app.on_message(filters.private & filters.command("settings"))
    async def settings_pm(_, msg):
        lang = get_lang(msg.from_user.id) if msg.from_user else "en"
        await msg.reply_text(tx(lang, "gs_pm"))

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
            await safe_edit(status, tx(lang, "not_found", q=esc(name)))
            sent = [status]
        elif kind == "fuzzy":
            lines = "\n".join(f"• {esc(opt_label(it, lang))}" for it in items)
            await safe_edit(status, tx(lang, "fuzzy_grp", q=esc(name), lines=lines))
            sent = [status]
        else:
            note = ""
            if kind == "many":
                others = "\n".join(f"• {esc(opt_label(it, lang))}" for it in items[1:])
                note = tx(lang, "other_matches", lines=others)
                bu = get_bot_user()
                if bu:
                    note += tx(lang, "pick_pm", u=bu)
            sent = await send_card(
                msg, items[0]["kind"], items[0]["id"], buttons=False, note=note, lang=lang
            )
            try:
                await status.delete()
            except Exception:
                pass
        asyncio.create_task(auto_delete(*sent, msg))

    @app.on_message(filters.group & filters.command("genre"))
    async def grp_genre(_, msg):
        cfg = gcfg(msg.chat.id)
        if not cfg["on"]:
            return
        lang = cfg["lang"]
        en = await ensure_genres("en", "movie")
        shown = await ensure_genres(lang, "movie")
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
            movies = await discover_genre(gid, lang, kind="movie")
            lines = [
                f"🎬 {esc(m['title'])} — {fmt_date(m.get('ott') or m['date'])}" for m in movies
            ]
            text = (
                tx(
                    lang,
                    "genre_head",
                    e=GENRE_EMOJI.get(gid, "🎞"),
                    g=esc(shown.get(gid, "")),
                    kind_lbl=tx(lang, "kind_movies"),
                )
                + "\n"
                + ("\n".join(lines) or tx(lang, "nothing"))
            )
        reply = await msg.reply_text(text)
        asyncio.create_task(auto_delete(reply, msg))

    # ---------- watchlist / notify ----------
    @app.on_message(filters.private & filters.command("notify"))
    async def notify_cmd(_, msg):
        u = msg.from_user
        uid = u.id
        await track_user(uid, u.first_name or "")
        lang = get_lang(uid)
        if not can_watch(uid):
            return await msg.reply_text(tx(lang, "wl_disabled"))
        name = " ".join(msg.command[1:]).strip()
        if not name:
            return await msg.reply_text(tx(lang, "wl_usage"))
        kind, items = await find_titles(name)
        if kind == "none":
            return await msg.reply_text(tx(lang, "not_found", q=esc(name)))
        if kind == "one":
            return await msg.reply_text(
                esc(await add_watch(uid, items[0]["kind"], items[0]["id"]))
            )
        head = (
            tx(lang, "wl_pick", n=len(items), q=esc(name))
            if kind == "many"
            else tx(lang, "wl_fuzzy", q=esc(name))
        )
        await msg.reply_text(head, reply_markup=choice_markup(items, "n", lang=lang))

    @app.on_message(filters.private & filters.command("watchlist"))
    async def watchlist_cmd(_, msg):
        u = msg.from_user
        uid = u.id
        await track_user(uid, u.first_name or "")
        lang = get_lang(uid)
        if not can_watch(uid):
            return await msg.reply_text(tx(lang, "wl_disabled"))
        text, markup = watch_view(uid)
        await msg.reply_text(text, reply_markup=markup)

    # ---------- admin commands ----------
    @app.on_message(filters.private & filters.command("feednow"))
    async def feed_now(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "feed_owner_needed"))
        if not FEED_TARGET:
            return await msg.reply_text(tx(lang, "feed_no_channel"))
        force = len(msg.command) > 1 and msg.command[1].lower() == "force"
        try:
            n = await feed_once(app, FEED_TARGET, get_bot_user, force=force)
        except Exception as e:
            return await msg.reply_text(tx(lang, "feed_failed", e=esc(e)))
        if n is None:
            return await msg.reply_text(tx(lang, "feed_already"))
        await msg.reply_text(tx(lang, "feed_ok", n=n) if n else tx(lang, "feed_none"))

    @app.on_message(filters.private & filters.command("stats"))
    async def stats_cmd(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "admin_only"))
        cs = cache_stats()
        ml_prefs = sum(1 for v in PREFS.values() if v == "ml")
        await msg.reply_text(
            tx(
                lang,
                "stats_head",
                users=len(set(USERS.keys()) | set(PREFS.keys())),
                groups=len(GROUPS),
                watches=len(WATCH),
                prefs=len(PREFS),
                ml_prefs=ml_prefs,
                storage=storage_name(),
                cache_size=cs["size"],
                hits=cs["hits"],
                misses=cs["misses"],
                last_feed=META.get("last_feed") or "—",
                uptime=fmt_uptime(time.time() - START_TIME),
                pub_wl="ON" if PUBLIC_WATCHLIST else "OFF",
                banned=len(banned_set()),
            )
        )

    @app.on_message(filters.private & filters.command("broadcast"))
    async def broadcast_cmd(_, msg):
        uid = msg.from_user.id if msg.from_user else 0
        lang = get_lang(uid)
        if not is_admin(uid):
            return await msg.reply_text(tx(lang, "admin_only"))
        btext = " ".join(msg.command[1:]).strip()
        src = msg.reply_to_message
        if not src and not btext:
            return await msg.reply_text(tx(lang, "bc_usage"))
        targets = sorted({int(k) for k in set(USERS.keys()) | set(PREFS.keys()) if re.fullmatch(r"\d+", k)})
        status = await msg.reply_text(tx(lang, "bc_start", n=len(targets)))
        ok = fail = 0
        for tid in targets:
            try:
                if src:
                    await src.copy(tid)
                else:
                    await app.send_message(tid, btext, disable_web_page_preview=True)
                ok += 1
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
                try:
                    if src:
                        await src.copy(tid)
                    else:
                        await app.send_message(tid, btext, disable_web_page_preview=True)
                    ok += 1
                except Exception:
                    fail += 1
            except Exception:
                fail += 1
            await asyncio.sleep(0.05)
        await safe_edit(status, tx(lang, "bc_done", ok=ok, fail=fail))

    # ---------- inline mode: @bot name ----------
    @app.on_inline_query()
    async def inline_search(_, q):
        lang = get_lang(q.from_user.id)
        text = (q.query or "").strip()
        pm = dict(switch_pm_text=tx(lang, "in_open"), switch_pm_parameter="inline")
        try:
            if len(text) < 2:
                return await q.answer([], cache_time=1, is_personal=True, **pm)
            found = {}
            for lst in await asyncio.gather(_search("movie", text), _search("tv", text)):
                for it in lst:
                    found[(it["kind"], it["id"])] = it
            ranked = sorted(
                found.values(), key=lambda it: (score(text, it), it["pop"]), reverse=True
            )
            items = [it for it in ranked if score(text, it) >= 0.5][:5]
            if not items or score(text, items[0]) < 0.8:
                _, items = await find_titles(text)
            if not items:
                return await q.answer(
                    [],
                    cache_time=5,
                    is_personal=True,
                    switch_pm_text=tx(lang, "in_none"),
                    switch_pm_parameter="inline",
                )
            items = items[:5]
            details = await asyncio.gather(
                *[get_detail(it["kind"], it["id"], lang) for it in items]
            )
            results = []
            for it, d in zip(items, details):
                if not (d.get("title") or d.get("name")):
                    continue
                caption, poster, rows = build_card(d, it["kind"], lang)
                # callback buttons (Similar) cannot work inside inline messages: keep URL buttons only
                rows = [[b for b in r if getattr(b, "url", None)] for r in rows]
                rows = [r for r in rows if r]
                body = caption
                if poster:
                    body = f'<a href="{poster}">\u200b</a>' + caption
                results.append(
                    InlineQueryResultArticle(
                        id=f"{it['kind'][0]}{it['id']}",
                        title=opt_label(it, lang),
                        description=short_status(d, it["kind"], lang),
                        input_message_content=InputTextMessageContent(
                            body,
                            parse_mode=ParseMode.HTML,
                            disable_web_page_preview=not poster,
                        ),
                        thumb_url=poster.replace("/w500/", "/w92/") if poster else None,
                        reply_markup=InlineKeyboardMarkup(rows) if rows else None,
                    )
                )
            await q.answer(results, cache_time=30, is_personal=True, **pm)
        except QueryIdInvalid:
            pass
