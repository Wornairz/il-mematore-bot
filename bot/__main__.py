"""python -m bot"""
import asyncio
import logging
from contextlib import suppress

from dotenv import load_dotenv

from .agent import build_agent, server_toolset
from .config import Config
from .model import build_model
from .telegram import run

log = logging.getLogger("bot")


async def main():
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # At INFO it logs every address it calls, and Telegram's contain the token of the bot.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    config = Config.from_env()
    server = server_toolset(config)
    try:
        model = build_model(config.model, config.api_key, config.base_url)
    except ValueError as e:   # such as a missing key, or a provider that does not exist
        raise SystemExit(str(e)) from None
    agent = build_agent(model, server)
    log.info("Starting the Il Mematore server. The first time it takes a few minutes.")
    async with server:
        # Fail now if it does not work, and have the search ready before the first message.
        await server.direct_call_tool("search_memes", {"query": "drake", "n": 1})
        await run(config, agent)


with suppress(KeyboardInterrupt):
    asyncio.run(main())
