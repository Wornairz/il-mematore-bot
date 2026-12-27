"""python -m bot"""
import asyncio
import logging
from contextlib import suppress

from dotenv import load_dotenv
from pydantic_ai.exceptions import UserError

from .agent import build_agent, server_toolset
from .config import Config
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
        agent = build_agent(config.model, server)
    except UserError as e:   # such as a missing API key
        raise SystemExit(str(e)) from None
    log.info("Starting the Il Mematore server. The first time it takes a few minutes.")
    async with server:
        # Fail now if it does not work, and have the search ready before the first message.
        await server.direct_call_tool("search_memes", {"query": "drake", "n": 1})
        await run(config, agent)


with suppress(KeyboardInterrupt):
    asyncio.run(main())
