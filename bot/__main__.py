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
    server = server_toolset(config.server_url)
    try:
        model = build_model(config.model, config.api_key, config.base_url)
    except ValueError as e:   # such as a missing key, or a provider that does not exist
        raise SystemExit(str(e)) from None
    agent = build_agent(model, server)
    log.info("Connecting to the Il Mematore server at %s", config.server_url)
    try:
        async with server:
            # Fail now if it does not work, and have the search ready before the first message.
            log.info("The first search can take a few minutes.")
            await server.direct_call_tool("search_memes", {"query": "drake", "english": "drake", "language": "", "n": 1})
    except Exception as e:
        raise SystemExit(f"The Il Mematore server at {config.server_url} does not answer: {e}\n"
                         "Is it running? Start it with: python -m mematore.server --http") from None
    async with server:
        await run(config, agent, server)


with suppress(KeyboardInterrupt):
    asyncio.run(main())
