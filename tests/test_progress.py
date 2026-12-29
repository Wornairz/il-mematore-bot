import asyncio
from unittest.mock import AsyncMock

import pytest

from bot import progress
from bot.agent import Turn
from bot.messages import IT


def test_fast_requests_show_no_message():
    chat = AsyncMock()

    async def run():
        async with progress.progress(chat, IT):
            await asyncio.sleep(0)

    asyncio.run(run())
    chat.send_message.assert_not_awaited()


def test_slow_request_updates_one_silent_message_and_cleans_up_on_error(monkeypatch):
    monkeypatch.setattr(progress, "SHOW_AFTER", 0.001)
    monkeypatch.setattr(progress, "REFRESH", 0.001)
    chat, message = AsyncMock(), AsyncMock()
    sent, edited = asyncio.Event(), asyncio.Event()
    turn = Turn(stage="search")

    async def send(*args, **kwargs):
        sent.set()
        return message

    chat.send_message.side_effect = send
    message.edit_text.side_effect = lambda text: edited.set()

    async def run():
        async with progress.progress(chat, IT, turn):
            await asyncio.wait_for(sent.wait(), 2)
            turn.stage = "render"
            await asyncio.wait_for(edited.wait(), 2)
            raise ValueError("render failed")

    with pytest.raises(ValueError, match="render failed"):
        asyncio.run(run())
    chat.send_message.assert_awaited_once_with(IT.searching, disable_notification=True)
    message.edit_text.assert_awaited_once_with(IT.rendering)
    message.delete.assert_awaited_once()


def test_status_error_cannot_break_the_result(monkeypatch):
    monkeypatch.setattr(progress, "SHOW_AFTER", 0.001)
    chat = AsyncMock()
    chat.send_message.side_effect = RuntimeError("unavailable")

    async def run():
        async with progress.progress(chat, IT):
            await asyncio.sleep(0.05)

    asyncio.run(run())
    chat.send_message.assert_awaited_once()
