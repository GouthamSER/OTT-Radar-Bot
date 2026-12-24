"""English and Malayalam localization strings and formatting helpers."""
import html
import datetime
from ottradar.config import IST

LANGS = {
    "en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam",
    "kn": "Kannada", "mr": "Marathi", "bn": "Bengali", "pa": "Punjabi", "ko": "Korean",
    "ja": "Japanese", "zh": "Chinese", "es": "Spanish", "fr": "French", "de": "German",
    "it": "Italian", "th": "Thai", "ru": "Russian", "tr": "Turkish",
}

LANGS_ML = {
    "ml": "മലയാളം", "ta": "തമിഴ്", "hi": "ഹിന്ദി", "te": "തെലുങ്ക്", "kn": "കന്നഡ",
    "en": "ഇംഗ്ലീഷ്", "ko": "കൊറിയൻ", "ja": "ജാപ്പനീസ്", "es": "സ്പാനിഷ്",
    "mr": "മറാത്തി", "bn": "ബംഗാളി", "pa": "പഞ്ചാബി",
}

T = {
    "en": {
        "streaming": "✅ <b>Streaming now</b>",
        "today_ott": "🔥 <b>Releasing on OTT today</b>",
        "soon": "⏳ <b>Coming to OTT soon</b>",
        "plat_na": "📺 Platform: <i>not confirmed yet</i>",
        "plat_note": "📺 Platform: <b>{x}</b>",
        "plat_region": "📺 Likely: <b>{x}</b> <i>(streams there, India not confirmed)</i>",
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
        "cast_line": "👥 <i>{names}</i>",
        "trailer": "▶️ Trailer",
        "watch": "📺 Where to watch",
        "imdb": "IMDb",
        "similar_btn": "🔀 Similar",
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
        "up_title": "📅 <b>OTT {label}</b>",
        "win_today": "today",
        "win_week": "this week",
        "win_month": "this month",
        "tab_today": "Today",
        "tab_week": "This week",
        "tab_month": "This month",
        "sec_movies": "🎬 <b>Movies</b>",
        "sec_series": "📺 <b>Series</b>",
        "sec_ml": "🌴 <b>Malayalam</b>",
        "up_empty": "😕 <i>Nothing listed yet. TMDB adds OTT dates late, check again soon.</i>",
        "up_checking": "🔎 <i>Checking releases…</i>",
        "btn_up": "📅 OTT Releases",
        "btn_trending": "🔥 Trending",
        "btn_theatres": "🎟 Theatres",
        "btn_platforms": "📺 Platforms",
        "btn_watchlist": "🔔 Watchlist",
        "btn_genres": "🎭 Genres",
        "btn_regional": "🌴 By language",
        "gm_pick": "🎭 <b>Pick a genre</b>",
        "rgm_pick": "🌴 <b>OTT this week by language</b>",
        "btn_movies": "🎬 Movies",
        "btn_series": "📺 Series",
        "btn_all": "🌐 All",
        "btn_now": "🎥 In Theatres",
        "btn_soon_th": "🗓 Coming Soon",
        "btn_day": "Today",
        "btn_week": "This week",
        "btn_back": "⬅️ Back",
        "btn_back_genres": "⬅️ Back to genres",
        "btn_back_plats": "⬅️ Back to platforms",
        "btn_lang": "🌐 Language",
        "genre_head": "{e} <b>{g}</b> — {kind_lbl} on OTT\n",
        "kind_movies": "Movies",
        "kind_tv": "Series",
        "tap": "<i>Tap a title 👇</i>",
        "nothing": "😕 <i>Nothing found.</i>",
        "loading": "⏳ Loading…",
        "could_not": "😕 Could not load. Try again.",
        "lang_pick": "🌐 <b>Choose language</b>\nഭാഷ തിരഞ്ഞെടുക്കൂ",
        "lang_set": "✅ English",
        "admin_extra": "📊 <b>/stats</b> · 📣 <b>/broadcast</b> · 📢 <b>/feednow</b> · 🚫 <b>/ban</b> <i>(admin)</i>\n",
        "watch_hint": "🔔 <b>/notify name</b> — get alerted on OTT release\n",
        "welcome": (
            "👋 Hey <b>{name}</b>!\n\n📡 <b>OTT Radar</b>\n"
            "<i>Find where any movie or series is streaming in India.</i>\n\n"
            "🎬 Type a <b>movie / series name</b> to check\n"
            "📅 Browse <b>OTT Releases</b>, <b>Trending</b>, <b>Theatres</b> & <b>Platforms</b>\n"
            "🎲 <b>/random</b> pick · 🎭 <b>/actor name</b> filmography\n"
            "{watch_line}"
            "🎭 Or browse by <b>genre</b> / <b>language</b> 👇\n{extra}\n"
            "<i>Made with 💙 by Goutham Josh</i>"
        ),
        "grp_help": (
            "📡 <b>OTT Radar</b>\n\n"
            "🎬 <code>/ott name</code> — movie or series OTT status\n"
            "📅 <code>/upcoming</code> — OTT releases this week\n"
            "🔥 <code>/trending</code> — trending in India\n"
            "🎟 <code>/theatres</code> — in theatres & upcoming\n"
            "📺 <code>/platform netflix</code> — browse by OTT app\n"
            "🌴 <code>/malayalam</code> · 🪔 <code>/tamil</code> · 🎬 <code>/hindi</code> · ⚡ <code>/telugu</code> · 🌟 <code>/kannada</code>\n"
            "🎭 <code>/genre action</code> — OTT releases by genre\n"
            "🎲 <code>/random netflix</code> — random pick · 🎭 <code>/actor Mohanlal</code>\n"
            "⚙️ <code>/settings</code> — group admins only\n\n"
            "<i>Open my PM for buttons & alerts 👇</i>"
        ),
        "ott_usage": "ℹ️ Use: <code>/ott movie or series name</code>",
        "genres_head": "🎭 <b>Genres</b>\n",
        "genres_use": "\n\nUse: <code>/genre action</code>",
        "feed_head": "🆕 <b>New on OTT today</b>",
        "feed_bot": "\n\n🤖 Check any title: t.me/{u}",
        "al_head": "🔔 <b>OTT alert</b>",
        "al_live": "✅ <b>Now streaming</b> on {x}",
        "al_rent": "🛒 <b>Now on Rent / Buy</b>: {x}",
        "al_date": "⏳ <b>OTT date announced</b>\n📅 {d} · {c}",
        "al_today": "🔥 <b>Releasing on OTT today</b> (<i>platform not listed yet — still watching</i>)",
        "al_rel": "✅ <b>Released on OTT</b> ({d})\n📺 Platform not listed yet",
        "al_next_ep": "⏭ <b>New episode date</b>: S{s}E{e} · {d} ({c})",
        "al_changed": "📅 <b>Date changed</b>\n",
        "al_removed": "🗑 <i>Removed from your watchlist.</i>",
        "rg_title": "📅 <b>{n} OTT this week</b>",
        "rg_checking": "🔎 <i>Checking {n} releases…</i>",
        "tr_title": "🔥 <b>Trending in India</b> ({w})",
        "th_now_title": "🎥 <b>Running in theatres (India)</b>",
        "th_soon_title": "🗓 <b>Coming soon to theatres (India)</b>",
        "pl_pick": "📺 <b>Browse by OTT platform</b>\n<i>Pick a streaming app 👇</i>",
        "pl_title": "{e} <b>{n}</b> — {kind_lbl} in India",
        "pl_unavailable": "😕 <i>Could not find this platform on TMDB India right now.</i>",
        "pl_usage": "ℹ️ Use: <code>/platform netflix</code>\nAvailable: {list}",
        "sim_title": "🔀 <b>Similar to {t}</b>",
        "sim_empty": "😕 <i>No similar titles found.</i>",
        "gs_title": (
            "⚙️ <b>Group settings</b>\n\n"
            "🌐 Language: <b>{l}</b>\n🗑 Auto delete: <b>{d}</b>\n📡 Bot: <b>{s}</b>\n\n"
            "<i>Group admins can change these.</i>"
        ),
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
        "in_rent": "🛒 Rent/Buy: {x}",
        "in_date": "⏳ OTT: {d}",
        "in_rel": "✅ OTT release: {d}",
        "in_none_ott": "❓ No OTT info yet",
        # Watchlist / Notify
        "admin_only": "🔒 <b>Admin only.</b>",
        "admin_only_short": "🔒 Admin only",
        "removed_short": "🗑 Removed",
        "wl_disabled": "🔒 <b>Watchlist is currently admin only.</b>",
        "wl_usage": "🔔 Use: <code>/notify movie or series name</code>\nList: /watchlist",
        "wl_empty": "📭 <b>Watchlist empty</b>\nUse <code>/notify name</code>",
        "wl_head": "🔔 <b>Your watchlist</b> ({n}/{max})",
        "wl_head_admin": "🔔 <b>Your watchlist</b> ({n})",
        "wl_no_date": "no date yet",
        "wl_live": "✅ {t} is already streaming on {x}.",
        "wl_released": "✅ {t} already released on OTT ({d}).",
        "wl_already": "🔔 Already watching {t}.",
        "wl_limit": "⚠️ Watchlist limit reached ({max}). Remove one from /watchlist first.",
        "wl_added": "🔔 Watching {t}: {info}. I will PM you on updates.",
        "wl_info_date": "OTT date {d}",
        "wl_info_none": "no OTT date yet",
        "wl_pick": "🤔 <b>{n} matches</b> for <i>{q}</i>\n<i>Which one to watch? 👇</i>",
        "wl_fuzzy": "🔍 No exact match for <i>{q}</i>\n<b>Did you mean</b> 👇",
        # Feed / Admin
        "feed_owner_needed": "🚫 Admin only. Set <code>OWNER_ID</code> env.",
        "feed_no_channel": "ℹ️ Set <code>FEED_CHANNEL</code> env first.",
        "feed_already": "ℹ️ Today's feed was already posted. Use <code>/feednow force</code> to post again.",
        "feed_failed": "❌ Feed failed: <code>{e}</code>",
        "feed_ok": "✅ Posted {n} item(s).",
        "feed_none": "😕 Nothing releasing on OTT today.",
        "stats_head": (
            "📊 <b>OTT Radar Stats</b>\n\n"
            "👥 Users: <b>{users}</b>\n"
            "🏘 Groups: <b>{groups}</b>\n"
            "🔔 Active watches: <b>{watches}</b>\n"
            "🌐 Lang prefs: <b>{prefs}</b> (ML: {ml_prefs})\n"
            "💾 Storage: <b>{storage}</b>\n"
            "🧠 TMDB cache: <b>{cache_size}</b> entries ({hits} hits / {misses} misses)\n"
            "📢 Last feed: <b>{last_feed}</b>\n"
            "⏱ Uptime: <b>{uptime}</b>\n"
            "🔓 Public watchlist: <b>{pub_wl}</b>\n"
            "🚫 Banned: <b>{banned}</b>"
        ),
        "bc_usage": "📣 Reply to a message with <code>/broadcast</code>, or pass text: <code>/broadcast hello</code>",
        "bc_start": "📣 Sending broadcast to <b>{n}</b> users…",
        "bc_done": "✅ Broadcast complete.\nSent: <b>{ok}</b> · Failed: <b>{fail}</b>",
        # Guard / ban
        "rl_slow": "⏳ Slow down a little. Try again in {n}s.",
        "rl_slow_short": "⏳ Slow down ({n}s)",
        "in_cb_pm": "Open OTT Radar in PM to use this button.",
        "ban_usage": "ℹ️ Use: <code>/ban user_id</code> · <code>/unban user_id</code> · /banlist",
        "ban_done": "🚫 Banned <code>{uid}</code>.",
        "ban_already": "ℹ️ <code>{uid}</code> is already banned (or is an admin).",
        "unban_done": "✅ Unbanned <code>{uid}</code>.",
        "unban_not": "ℹ️ <code>{uid}</code> is not banned.",
        "banlist_head": "🚫 <b>Banned users</b> ({n})",
        "banlist_empty": "✅ <b>No banned users.</b>",
        # Random
        "btn_random": "🎲 Surprise me",
        "rnd_btn": "🎲 Another one",
        "rnd_head": "🎲 <b>Random pick</b>\n\n",
        "rnd_none": "😕 Nothing found for that filter. Try <code>/random</code> alone.",
        "rnd_bad": (
            "🎲 Use: <code>/random</code>\n"
            "Filters: platform, genre, language, series\n"
            "e.g. <code>/random netflix</code> · <code>/random thriller malayalam</code> · "
            "<code>/random series hotstar</code>"
        ),
        # Actor
        "ac_usage": "🎭 Use: <code>/actor Mohanlal</code> (actor or director name)",
        "ac_not_found": "😕 No person found for <b>{q}</b>.",
        "ac_head": "🎭 <b>{n}</b> · <i>{role}</i>",
        "ac_up": "🔜 <b>Upcoming</b>",
        "ac_latest": "🎞 <b>Latest</b>",
    },
    "ml": {
        "streaming": "✅ <b>ഇപ്പോൾ സ്ട്രീമിംഗ് ചെയ്യുന്നു</b>",
        "today_ott": "🔥 <b>ഇന്ന് OTT-യിൽ റിലീസ്</b>",
        "soon": "⏳ <b>ഉടൻ OTT-യിൽ വരുന്നു</b>",
        "plat_na": "📺 പ്ലാറ്റ്ഫോം: <i>ഇതുവരെ സ്ഥിരീകരിച്ചിട്ടില്ല</i>",
        "plat_note": "📺 പ്ലാറ്റ്ഫോം: <b>{x}</b>",
        "plat_region": "📺 സാധ്യത: <b>{x}</b> <i>(അവിടെ സ്ട്രീം ചെയ്യുന്നു, ഇന്ത്യ സ്ഥിരീകരിച്ചിട്ടില്ല)</i>",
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
        "cast_line": "👥 <i>{names}</i>",
        "trailer": "▶️ ട്രെയിലർ",
        "watch": "📺 എവിടെ കാണാം",
        "imdb": "IMDb",
        "similar_btn": "🔀 സമാനമായവ",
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
        "up_title": "📅 <b>OTT — {label}</b>",
        "win_today": "ഇന്ന്",
        "win_week": "ഈ ആഴ്ച",
        "win_month": "ഈ മാസം",
        "tab_today": "ഇന്ന്",
        "tab_week": "ഈ ആഴ്ച",
        "tab_month": "ഈ മാസം",
        "sec_movies": "🎬 <b>സിനിമകൾ</b>",
        "sec_series": "📺 <b>സീരീസുകൾ</b>",
        "sec_ml": "🌴 <b>മലയാളം</b>",
        "up_empty": "😕 <i>ഇതുവരെ ഒന്നും ലിസ്റ്റ് ചെയ്തിട്ടില്ല. TMDB-ൽ OTT തീയതി വൈകിയാണ് വരുന്നത്, പിന്നീട് നോക്കൂ.</i>",
        "up_checking": "🔎 <i>റിലീസുകൾ നോക്കുന്നു…</i>",
        "btn_up": "📅 OTT റിലീസുകൾ",
        "btn_trending": "🔥 ട്രെൻഡിംഗ്",
        "btn_theatres": "🎟 തിയേറ്ററിൽ",
        "btn_platforms": "📺 പ്ലാറ്റ്ഫോമുകൾ",
        "btn_watchlist": "🔔 വാച്ച്‌ലിസ്റ്റ്",
        "btn_genres": "🎭 വിഭാഗങ്ങൾ",
        "btn_regional": "🌴 ഭാഷ അനുസരിച്ച്",
        "gm_pick": "🎭 <b>വിഭാഗം തിരഞ്ഞെടുക്കൂ</b>",
        "rgm_pick": "🌴 <b>ഈ ആഴ്ച OTT — ഭാഷ അനുസരിച്ച്</b>",
        "btn_movies": "🎬 സിനിമകൾ",
        "btn_series": "📺 സീരീസ്",
        "btn_all": "🌐 എല്ലാം",
        "btn_now": "🎥 തിയേറ്ററിൽ",
        "btn_soon_th": "🗓 വരാനിരിക്കുന്നവ",
        "btn_day": "ഇന്ന്",
        "btn_week": "ഈ ആഴ്ച",
        "btn_back": "⬅️ തിരികെ",
        "btn_back_genres": "⬅️ വിഭാഗങ്ങളിലേക്ക്",
        "btn_back_plats": "⬅️ പ്ലാറ്റ്ഫോമുകളിലേക്ക്",
        "btn_lang": "🌐 ഭാഷ",
        "genre_head": "{e} <b>{g}</b> — {kind_lbl} OTT-യിൽ\n",
        "kind_movies": "സിനിമകൾ",
        "kind_tv": "സീരീസ്",
        "tap": "<i>ഒന്ന് തിരഞ്ഞെടുക്കൂ 👇</i>",
        "nothing": "😕 <i>ഒന്നും കണ്ടെത്തിയില്ല.</i>",
        "loading": "⏳ ലോഡ് ചെയ്യുന്നു…",
        "could_not": "😕 ലോഡ് ചെയ്യാനായില്ല. വീണ്ടും ശ്രമിക്കൂ.",
        "lang_pick": "🌐 <b>Choose language</b>\nഭാഷ തിരഞ്ഞെടുക്കൂ",
        "lang_set": "✅ മലയാളം",
        "admin_extra": "📊 <b>/stats</b> · 📣 <b>/broadcast</b> · 📢 <b>/feednow</b> · 🚫 <b>/ban</b> <i>(അഡ്മിൻ)</i>\n",
        "watch_hint": "🔔 <b>/notify പേര്</b> — OTT-യിൽ വരുമ്പോൾ അറിയിക്കും\n",
        "welcome": (
            "👋 നമസ്കാരം <b>{name}</b>!\n\n📡 <b>OTT Radar</b>\n"
            "<i>ഏത് സിനിമയും സീരീസും ഇന്ത്യയിൽ എവിടെ സ്ട്രീം ചെയ്യുന്നു എന്ന് കണ്ടെത്താം.</i>\n\n"
            "🎬 സിനിമ / സീരീസിന്റെ <b>പേര്</b> ടൈപ്പ് ചെയ്യൂ\n"
            "📅 <b>OTT റിലീസുകൾ</b>, <b>ട്രെൻഡിംഗ്</b>, <b>തിയേറ്റർ</b>, <b>പ്ലാറ്റ്ഫോം</b> എന്നിവ നോക്കൂ\n"
            "🎲 <b>/random</b> · 🎭 <b>/actor പേര്</b>\n"
            "{watch_line}"
            "🎭 അല്ലെങ്കിൽ <b>വിഭാഗം</b> തിരഞ്ഞെടുക്കൂ 👇\n{extra}\n"
            "<i>Made with 💙 by Goutham Josh</i>"
        ),
        "grp_help": (
            "📡 <b>OTT Radar</b>\n\n"
            "🎬 <code>/ott പേര്</code> — സിനിമ/സീരീസ് OTT സ്റ്റാറ്റസ്\n"
            "📅 <code>/upcoming</code> — ഈ ആഴ്ചത്തെ OTT റിലീസുകൾ\n"
            "🔥 <code>/trending</code> — ഇന്ത്യയിൽ ട്രെൻഡിംഗ്\n"
            "🎟 <code>/theatres</code> — തിയേറ്റർ റിലീസുകൾ\n"
            "📺 <code>/platform netflix</code> — ആപ്പ് അനുസരിച്ച് തിരയൂ\n"
            "🌴 <code>/malayalam</code> · 🪔 <code>/tamil</code> · 🎬 <code>/hindi</code> · ⚡ <code>/telugu</code> · 🌟 <code>/kannada</code>\n"
            "🎭 <code>/genre action</code> — വിഭാഗം അനുസരിച്ച്\n"
            "🎲 <code>/random netflix</code> · 🎭 <code>/actor Mohanlal</code>\n"
            "⚙️ <code>/settings</code> — ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് മാത്രം\n\n"
            "<i>ബട്ടണുകൾക്കും അലേർട്ടുകൾക്കും എന്റെ PM തുറക്കൂ 👇</i>"
        ),
        "ott_usage": "ℹ️ ഉപയോഗം: <code>/ott സിനിമയുടെ പേര്</code>",
        "genres_head": "🎭 <b>വിഭാഗങ്ങൾ</b>\n",
        "genres_use": "\n\nഉപയോഗം: <code>/genre action</code>",
        "feed_head": "🆕 <b>ഇന്ന് OTT-യിൽ പുതുതായി</b>",
        "feed_bot": "\n\n🤖 ഏത് ടൈറ്റിലും പരിശോധിക്കൂ: t.me/{u}",
        "al_head": "🔔 <b>OTT അലേർട്ട്</b>",
        "al_live": "✅ <b>ഇപ്പോൾ സ്ട്രീമിംഗ്</b>: {x}",
        "al_rent": "🛒 <b>വാടകയ്ക്ക് / വാങ്ങാൻ ലഭ്യം</b>: {x}",
        "al_date": "⏳ <b>OTT തീയതി പ്രഖ്യാപിച്ചു</b>\n📅 {d} · {c}",
        "al_today": "🔥 <b>ഇന്ന് OTT-യിൽ റിലീസ്</b> (<i>പ്ലാറ്റ്ഫോം ഇതുവരെ ലിസ്റ്റ് ചെയ്തിട്ടില്ല — തുടർന്നും നോക്കുന്നുണ്ട്</i>)",
        "al_rel": "✅ <b>OTT-യിൽ റിലീസ് ചെയ്തു</b> ({d})\n📺 പ്ലാറ്റ്ഫോം ലിസ്റ്റ് ചെയ്തിട്ടില്ല",
        "al_next_ep": "⏭ <b>അടുത്ത എപ്പിസോഡ് തീയതി</b>: S{s}E{e} · {d} ({c})",
        "al_changed": "📅 <b>തീയതി മാറി</b>\n",
        "al_removed": "🗑 <i>വാച്ച്‌ലിസ്റ്റിൽ നിന്ന് നീക്കി.</i>",
        "rg_title": "📅 <b>ഈ ആഴ്ച {n} OTT</b>",
        "rg_checking": "🔎 <i>{n} റിലീസുകൾ നോക്കുന്നു…</i>",
        "tr_title": "🔥 <b>ഇന്ത്യയിൽ ട്രെൻഡിംഗ്</b> ({w})",
        "th_now_title": "🎥 <b>തിയേറ്ററുകളിൽ ഓടുന്നത് (ഇന്ത്യ)</b>",
        "th_soon_title": "🗓 <b>തിയേറ്ററുകളിൽ വരാനിരിക്കുന്നത് (ഇന്ത്യ)</b>",
        "pl_pick": "📺 <b>OTT പ്ലാറ്റ്ഫോം തിരഞ്ഞെടുക്കൂ</b>",
        "pl_title": "{e} <b>{n}</b> — {kind_lbl} (ഇന്ത്യ)",
        "pl_unavailable": "😕 <i>ഈ പ്ലാറ്റ്ഫോം ഇപ്പോൾ TMDB ഇന്ത്യയിൽ കണ്ടെത്താനായില്ല.</i>",
        "pl_usage": "ℹ️ ഉപയോഗം: <code>/platform netflix</code>\nലഭ്യമായവ: {list}",
        "sim_title": "🔀 <b>{t} — സമാനമായവ</b>",
        "sim_empty": "😕 <i>സമാനമായവ കണ്ടെത്തിയില്ല.</i>",
        "gs_title": (
            "⚙️ <b>ഗ്രൂപ്പ് സെറ്റിംഗ്സ്</b>\n\n"
            "🌐 ഭാഷ: <b>{l}</b>\n🗑 ഓട്ടോ ഡിലീറ്റ്: <b>{d}</b>\n📡 ബോട്ട്: <b>{s}</b>\n\n"
            "<i>ഗ്രൂപ്പ് അഡ്മിൻമാർക്ക് ഇത് മാറ്റാം.</i>"
        ),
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
        "in_rent": "🛒 വാടക/വാങ്ങൽ: {x}",
        "in_date": "⏳ OTT: {d}",
        "in_rel": "✅ OTT റിലീസ്: {d}",
        "in_none_ott": "❓ OTT വിവരം ഇതുവരെ ഇല്ല",
        # Watchlist / Notify
        "admin_only": "🔒 <b>അഡ്മിൻമാർക്ക് മാത്രം.</b>",
        "admin_only_short": "🔒 അഡ്മിൻമാർക്ക് മാത്രം",
        "removed_short": "🗑 നീക്കി",
        "wl_disabled": "🔒 <b>വാച്ച്‌ലിസ്റ്റ് ഇപ്പോൾ അഡ്മിൻമാർക്ക് മാത്രം.</b>",
        "wl_usage": "🔔 ഉപയോഗം: <code>/notify സിനിമയുടെ പേര്</code>\nലിസ്റ്റ്: /watchlist",
        "wl_empty": "📭 <b>വാച്ച്‌ലിസ്റ്റ് ശൂന്യമാണ്</b>\n<code>/notify പേര്</code> ഉപയോഗിക്കൂ",
        "wl_head": "🔔 <b>നിങ്ങളുടെ വാച്ച്‌ലിസ്റ്റ്</b> ({n}/{max})",
        "wl_head_admin": "🔔 <b>നിങ്ങളുടെ വാച്ച്‌ലിസ്റ്റ്</b> ({n})",
        "wl_no_date": "തീയതി ഇല്ല",
        "wl_live": "✅ {t} ഇപ്പോൾ {x}-ൽ സ്ട്രീം ചെയ്യുന്നു.",
        "wl_released": "✅ {t} OTT-യിൽ റിലീസ് ചെയ്തു ({d}).",
        "wl_already": "🔔 {t} ഇതിനകം വാച്ച്‌ലിസ്റ്റിലുണ്ട്.",
        "wl_limit": "⚠️ വാച്ച്‌ലിസ്റ്റ് പരിധി ({max}) എത്തി. /watchlist-ൽ നിന്ന് ഒന്ന് നീക്കൂ.",
        "wl_added": "🔔 {t} വാച്ച്‌ലിസ്റ്റിൽ ചേർത്തു: {info}. അപ്ഡേറ്റ് വരുമ്പോൾ അറിയിക്കും.",
        "wl_info_date": "OTT തീയതി {d}",
        "wl_info_none": "OTT തീയതി ഇതുവരെ ഇല്ല",
        "wl_pick": "🤔 <i>{q}</i> — <b>{n} ഫലങ്ങൾ</b>\n<i>ഏതാണ് ചേർക്കേണ്ടത്? 👇</i>",
        "wl_fuzzy": "🔍 <i>{q}</i> കൃത്യമായി കണ്ടെത്തിയില്ല\n<b>ഇതാണോ ഉദ്ദേശിച്ചത്?</b> 👇",
        # Feed / Admin
        "feed_owner_needed": "🚫 അഡ്മിൻമാർക്ക് മാത്രം. <code>OWNER_ID</code> സെറ്റ് ചെയ്യൂ.",
        "feed_no_channel": "ℹ️ ആദ്യം <code>FEED_CHANNEL</code> സെറ്റ് ചെയ്യൂ.",
        "feed_already": "ℹ️ ഇന്നത്തെ ഫീഡ് ഇതിനകം പോസ്റ്റ് ചെയ്തു. വീണ്ടും പോസ്റ്റ് ചെയ്യാൻ <code>/feednow force</code>.",
        "feed_failed": "❌ ഫീഡ് പരാജയപ്പെട്ടു: <code>{e}</code>",
        "feed_ok": "✅ {n} എണ്ണം പോസ്റ്റ് ചെയ്തു.",
        "feed_none": "😕 ഇന്ന് OTT റിലീസ് ഒന്നും ഇല്ല.",
        "stats_head": (
            "📊 <b>OTT Radar സ്റ്റാറ്റ്സ്</b>\n\n"
            "👥 ഉപയോക്താക്കൾ: <b>{users}</b>\n"
            "🏘 ഗ്രൂപ്പുകൾ: <b>{groups}</b>\n"
            "🔔 വാച്ച്‌ലിസ്റ്റ്: <b>{watches}</b>\n"
            "🌐 ഭാഷ: <b>{prefs}</b> (ML: {ml_prefs})\n"
            "💾 സ്റ്റോറേജ്: <b>{storage}</b>\n"
            "🧠 TMDB കാഷ്: <b>{cache_size}</b> ({hits} ഹിറ്റ് / {misses} മിസ്)\n"
            "📢 അവസാന ഫീഡ്: <b>{last_feed}</b>\n"
            "⏱ അപ്‌ടൈം: <b>{uptime}</b>\n"
            "🔓 പബ്ലിക് വാച്ച്‌ലിസ്റ്റ്: <b>{pub_wl}</b>\n"
            "🚫 ബാൻ: <b>{banned}</b>"
        ),
        "bc_usage": "📣 സന്ദേശത്തിന് മറുപടിയായി <code>/broadcast</code> അയക്കൂ, അല്ലെങ്കിൽ <code>/broadcast hello</code>",
        "bc_start": "📣 <b>{n}</b> ഉപയോക്താക്കൾക്ക് സന്ദേശം അയക്കുന്നു…",
        "bc_done": "✅ ബ്രോഡ്കാസ്റ്റ് കഴിഞ്ഞു.\nഅയച്ചു: <b>{ok}</b> · പരാജയം: <b>{fail}</b>",
        # Guard / ban
        "rl_slow": "⏳ കുറച്ച് പതുക്കെ. {n} സെക്കൻഡ് കഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ.",
        "rl_slow_short": "⏳ പതുക്കെ ({n}s)",
        "in_cb_pm": "ഈ ബട്ടൺ ഉപയോഗിക്കാൻ PM-ൽ OTT Radar തുറക്കൂ.",
        "ban_usage": "ℹ️ ഉപയോഗം: <code>/ban user_id</code> · <code>/unban user_id</code> · /banlist",
        "ban_done": "🚫 <code>{uid}</code> ബാൻ ചെയ്തു.",
        "ban_already": "ℹ️ <code>{uid}</code> ഇതിനകം ബാൻ ചെയ്തതാണ് (അല്ലെങ്കിൽ അഡ്മിൻ).",
        "unban_done": "✅ <code>{uid}</code> അൺബാൻ ചെയ്തു.",
        "unban_not": "ℹ️ <code>{uid}</code> ബാൻ ചെയ്തിട്ടില്ല.",
        "banlist_head": "🚫 <b>ബാൻ ചെയ്തവർ</b> ({n})",
        "banlist_empty": "✅ <b>ബാൻ ചെയ്തവർ ആരുമില്ല.</b>",
        # Random
        "btn_random": "🎲 ഒരെണ്ണം തിരഞ്ഞെടുക്കൂ",
        "rnd_btn": "🎲 മറ്റൊന്ന്",
        "rnd_head": "🎲 <b>റാൻഡം പിക്ക്</b>\n\n",
        "rnd_none": "😕 ഈ ഫിൽട്ടറിൽ ഒന്നും കണ്ടെത്തിയില്ല. <code>/random</code> മാത്രം ശ്രമിക്കൂ.",
        "rnd_bad": (
            "🎲 ഉപയോഗം: <code>/random</code>\n"
            "ഫിൽട്ടർ: പ്ലാറ്റ്ഫോം, വിഭാഗം, ഭാഷ, series\n"
            "ഉദാ: <code>/random netflix</code> · <code>/random thriller malayalam</code> · "
            "<code>/random series hotstar</code>"
        ),
        # Actor
        "ac_usage": "🎭 ഉപയോഗം: <code>/actor Mohanlal</code> (നടൻ / സംവിധായകന്റെ പേര്)",
        "ac_not_found": "😕 <b>{q}</b> എന്ന വ്യക്തിയെ കണ്ടെത്തിയില്ല.",
        "ac_head": "🎭 <b>{n}</b> · <i>{role}</i>",
        "ac_up": "🔜 <b>വരാനിരിക്കുന്നവ</b>",
        "ac_latest": "🎞 <b>പുതിയവ</b>",
    },
}


def tx(lang, key, **kw):
    s = T.get(lang, T["en"]).get(key) or T["en"][key]
    return s.format(**kw) if kw else s


def esc(x):
    return html.escape(str(x or ""))


def lang_name(code, lang="en"):
    if lang == "ml" and code in LANGS_ML:
        return LANGS_ML[code]
    return LANGS.get(code, (code or "").upper())


def today_ist():
    return datetime.datetime.now(IST).date()


def fmt_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d %b %Y (%a)")
    except Exception:
        return iso or ""


def short_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%a %d %b")
    except Exception:
        return iso or ""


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


def fmt_uptime(seconds):
    s = int(max(0, seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m or not parts:
        parts.append(f"{m}m")
    return " ".join(parts)
