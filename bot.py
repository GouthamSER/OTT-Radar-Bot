"""
OTT Radar Bot - Telegram movie & series OTT checker (India)
Idea & Dev: Goutham Josh (GouthamSER)
"""
import asyncio

# py3.12+/3.13+/3.14+: pyrogram needs an active event loop BEFORE import
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

from aiohttp import web
from pyrogram import Client, idle
from pyrogram.enums import ParseMode

from ottradar.config import (
    API_HASH,
    API_ID,
    BOT_TOKEN,
    FEED_TARGET,
    PORT,
    SELF_URL,
    SET_COMMANDS,
    validate_required,
)
from ottradar.handlers import register_bot_commands, register_handlers
from ottradar.loops import feed_loop, ping_loop, watch_loop
from ottradar.storage import load_all, register_admin_sender
from ottradar.tmdb import close_http

BOT_USER = None


def get_bot_user():
    return BOT_USER


async def health(_):
    return web.Response(text="OK")


async def main():
    global BOT_USER
    validate_required()

    app = Client(
        "ottbot",
        api_id=API_ID,
        api_hash=API_HASH,
        bot_token=BOT_TOKEN,
        in_memory=True,
        parse_mode=ParseMode.HTML,
    )

    async def send_admin_pm(uid, text):
        await app.send_message(uid, text)

    register_admin_sender(send_admin_pm)
    register_handlers(app, get_bot_user)

    server = web.Application()
    server.router.add_get("/", health)
    server.router.add_get("/health", health)
    runner = web.AppRunner(server)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    tasks = []
    try:
        await app.start()
        BOT_USER = (await app.get_me()).username
        print(f"Bot started as @{BOT_USER}")
        if SET_COMMANDS:
            await register_bot_commands(app)
        await load_all()
        tasks.append(asyncio.create_task(watch_loop(app)))
        if FEED_TARGET:
            tasks.append(asyncio.create_task(feed_loop(app, get_bot_user)))
        if SELF_URL:
            tasks.append(asyncio.create_task(ping_loop()))
        await idle()
    finally:
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await close_http()
        if app.is_connected:
            await app.stop()
        await runner.cleanup()


if __name__ == "__main__":
    LOOP.run_until_complete(main())
