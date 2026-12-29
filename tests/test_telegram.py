"""The bot with a fake Telegram: the updates go in, the calls to the Bot API are written down."""
import asyncio
import json
from datetime import date

import pytest
from pydantic_ai import BinaryContent
from pydantic_ai.messages import UserPromptPart
from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

from bot import telegram
from bot.chats import MAX_PHOTOS, MAX_TURNS, Chat, DailyLimit
from bot.config import Config
from bot.messages import EN, IT, messages_for
from conftest import jpeg


class FakeTelegram(BaseRequest):
    def __init__(self):
        self.sent = []   # (method, parameters)
        self.file = jpeg()

    read_timeout = 5

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **_):
        name = url.rsplit("/", 1)[-1]
        if "/file/" in url:
            return 200, self.file
        parameters = request_data.parameters if request_data else {}
        if name == "getMe":
            result = {"id": 1, "is_bot": True, "first_name": "Mematore", "username": "mematore_test_bot"}
        elif name == "getFile":
            result = {"file_id": parameters["file_id"], "file_unique_id": "u", "file_path": "photos/1.jpg"}
        elif name == "sendChatAction":
            result = True
        else:
            self.sent.append((name, parameters))
            result = {"message_id": 100, "date": 0, "chat": {"id": 7, "type": "private"}}
        return 200, json.dumps({"ok": True, "result": result}).encode()

    def texts(self):
        return [p["text"] for name, p in self.sent if name == "sendMessage"]

    def pictures(self):
        return [p for name, p in self.sent if name == "sendPhoto"]


def message(n, user=7, chat_type="private", language=None, **content):
    return {"update_id": n, "message": {
        "message_id": n, "date": 0, "chat": {"id": user, "type": chat_type},
        "from": {"id": user, "is_bot": False, "first_name": "A", "username": "ale", "language_code": language},
        **content}}


def photo(**more):
    return {"photo": [{"file_id": "f", "file_unique_id": "u", "width": 1200, "height": 900, "file_size": 1000}], **more}


def talk(config, agent, *batches):
    """Delivers the updates: those of one batch arrive together. Returns the fake Telegram and the bot."""
    fake = FakeTelegram()

    async def run():
        app = telegram.build_application(config, agent, Application.builder().request(fake).get_updates_request(fake))
        async with app:
            for batch in batches:
                updates = [Update.de_json(u, app.bot) for u in batch]
                await asyncio.gather(*(app.process_update(u) for u in updates))
        return app.bot_data["bot"]

    return fake, asyncio.run(run())


def user_content(request):
    """The content of the last user prompt the model received."""
    messages = request[0]
    return [p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)][-1]


def test_start_needs_no_model(config, agent, script):
    fake, _ = talk(config, agent, [message(1, text="/start", entities=[{"type": "bot_command", "offset": 0, "length": 6}])])
    assert fake.texts() == [EN.hello] and not script.requests


@pytest.mark.parametrize("code, expected", [("it", IT), ("IT-ch", IT), ("en-US", EN), ("fr", EN), (None, EN)])
def test_telegram_language(code, expected):
    assert messages_for(code) is expected


def test_language_is_selected_for_each_message():
    fake, _ = talk(Config("123:test"), None, [message(1, language="it-IT", **photo())],
                   [message(2, language="en", **photo())])
    assert fake.texts() == [IT.got_photo, EN.got_photo]


def test_localized_access_denied():
    fake, _ = talk(Config("123:test", allowed_users=frozenset({"other"})), None, [message(1, language="it", text="ciao")])
    assert fake.texts() == [IT.private.format(user_id=7)]


def test_a_request_gets_the_meme_and_the_reply(config, agent, script):
    script.steps = [[("render_meme", {"slug": "drake", "texts": ["a", "b"], "layout": "boxes"})], "Ecco"]
    fake, _ = talk(config, agent, [message(1, text="drake: a, b")])
    assert [name for name, _ in fake.sent] == ["sendPhoto", "sendMessage"] and fake.texts() == ["Ecco"]


def test_a_photo_alone_waits_for_what_to_do_with_it(config, agent, script, server):
    script.steps = [[("render_meme", {"slug": "drake", "images": ["photo:1"]})], "Fatto"]
    fake, bot = talk(config, agent, [message(1, **photo())], [message(2, text="mettila su drake")])
    assert fake.texts() == [EN.got_photo, "Fatto"] and len(fake.pictures()) == 1
    content = user_content(script.requests[0])
    assert content[0] == "photo:1:" and isinstance(content[1], BinaryContent) and content[2] == "mettila su drake"
    assert server.calls("render_meme")[0]["arguments"]["images"][0].startswith("data:image/webp")
    assert bot.chats[7].unseen == []


def test_an_album_is_one_request(config, agent, script, monkeypatch):
    monkeypatch.setattr(telegram, "ALBUM_WAIT", 0.2)
    script.steps = ["ok"]
    fake, _ = talk(config, agent, [message(1, **photo(media_group_id="g", caption="metti loro due")),
                                   message(2, **photo(media_group_id="g"))])
    content = user_content(script.requests[0])
    assert [c for c in content if isinstance(c, str)] == ["photo:1:", "photo:2:", "metti loro due"]
    assert fake.texts() == ["ok"] and len(script.requests) == 1


def test_the_conversation_is_remembered_per_chat(config, agent, script):
    script.steps = ["uno", "due", "tre"]
    talk(config, agent, [message(1, text="primo")], [message(2, text="secondo")], [message(3, user=8, text="altro")])
    assert "primo" in str(script.requests[1][0])
    assert "primo" not in str(script.requests[2][0])


def test_a_file_that_is_not_a_picture(config, agent, script):
    fake = FakeTelegram()
    fake.file = b"not a picture"

    async def run():
        app = telegram.build_application(config, agent, Application.builder().request(fake).get_updates_request(fake))
        async with app:
            document = {"file_id": "f", "file_unique_id": "u", "mime_type": "image/png", "file_size": 13}
            await app.process_update(Update.de_json(message(1, document=document, caption="drake"), app.bot))

    asyncio.run(run())
    assert fake.texts() == [EN.bad_picture] and not script.requests


def test_only_text_and_photos_in_private_chats(config, agent, script):
    sticker = {"file_id": "s", "file_unique_id": "s", "type": "regular", "width": 1, "height": 1,
               "is_animated": False, "is_video": False}
    fake, _ = talk(config, agent, [message(1, sticker=sticker)], [message(2, chat_type="group", text="drake")])
    assert fake.texts() == [EN.unsupported] and not script.requests


def test_strangers_are_turned_away(config, agent, script):
    config.allowed_users = frozenset({"someoneelse"})
    fake, _ = talk(config, agent, [message(1, text="drake")])
    assert "private" in fake.texts()[0] and "7" in fake.texts()[0] and not script.requests
    assert Config("t", allowed_users=frozenset({"ale"})).allows(7, "Ale")
    assert Config("t", allowed_users=frozenset({"7"})).allows(7, None)


def test_the_daily_limit(config, agent, script):
    config.daily_limit = 1
    script.steps = ["ok"]
    fake, _ = talk(config, agent, [message(1, text="a")], [message(2, text="b")])
    assert fake.texts() == ["ok", EN.limit_reached]
    days = iter([date(2026, 1, 1), date(2026, 1, 1), date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 2)])
    limit = DailyLimit(1, today=lambda: next(days))
    assert [limit.take(1), limit.take(1), limit.take(1)] == [True, False, True]


def test_a_failure_of_the_model_is_said(config, agent, script):
    script.steps = []   # the model has nothing to say: it raises
    fake, bot = talk(config, agent, [message(1, text="drake")])
    assert fake.texts() == [EN.failed] and bot.chats[7].turns == []


def test_old_things_are_forgotten():
    chat = Chat()
    for n in range(MAX_PHOTOS + 2):
        chat.add_photo(n)
    assert list(chat.photos)[0] == "photo:3" and chat.unseen == list(chat.photos)
    for n in range(MAX_TURNS + 1):
        chat.remember([n])
    assert chat.history == list(range(1, MAX_TURNS + 1)) and chat.unseen == []
