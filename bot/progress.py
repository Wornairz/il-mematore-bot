"""Short-lived Telegram status for slow work. A failed hint must never lose a result."""
import asyncio
from contextlib import asynccontextmanager, suppress

from telegram.constants import ChatAction

SHOW_AFTER = 3
REFRESH = 1


async def _typing(chat):
    while True:
        with suppress(Exception):
            await chat.send_action(ChatAction.TYPING)
        await asyncio.sleep(4)


async def _status(chat, ui, turn, done):
    message = None
    last = None
    delay = SHOW_AFTER
    try:
        while not done.is_set():
            try:
                await asyncio.wait_for(done.wait(), timeout=delay)
                return
            except asyncio.TimeoutError:
                delay = REFRESH
            if done.is_set():
                return
            stage = turn.stage if turn else "search"
            text = {"start": ui.working, "search": ui.searching, "render": ui.rendering}[stage]
            if message is None:
                message = await chat.send_message(text, disable_notification=True)
            elif text != last:
                await message.edit_text(text)
            last = text
    finally:
        if message is not None:
            await message.delete()


@asynccontextmanager
async def progress(chat, ui, turn=None):
    done = asyncio.Event()
    typing = asyncio.create_task(_typing(chat))
    status = asyncio.create_task(_status(chat, ui, turn, done))
    try:
        yield
    finally:
        typing.cancel()
        # Let any in-flight send finish so its message can still be removed.
        done.set()
        await asyncio.gather(typing, status, return_exceptions=True)
