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
from bot.chats import MAX_PHOTOS, MAX_TURNS, Chat, DailyLimit, Meme
from bot.config import Config
from bot.messages import EN, IT, messages_for
from conftest import jpeg


class FakeTelegram(BaseRequest):
    def __init__(self):
        self.sent = []   # (method, parameters)
        self.next_id = 100
        self.file = jpeg()
        self.documents = []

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
        if name == "sendDocument":
            self.documents.append(request_data.multipart_data["document"])
        if name == "getMe":
            result = {"id": 1, "is_bot": True, "first_name": "Mematore", "username": "mematore_test_bot"}
        elif name == "getFile":
            result = {"file_id": parameters["file_id"], "file_unique_id": "u", "file_path": "photos/1.jpg"}
        elif name == "sendChatAction":
            result = True
        elif name in ("setMyCommands", "answerCallbackQuery"):
            self.sent.append((name, parameters))
            result = True
        else:
            self.sent.append((name, parameters))
            result = {"message_id": self.next_id, "date": 1, "chat": {"id": parameters["chat_id"], "type": "private"}}
            if name == "sendMediaGroup":
                result = [dict(result, message_id=self.next_id + i) for i in range(len(parameters["media"]))]
                self.next_id += len(result)
            else:
                self.next_id += 1
        return 200, json.dumps({"ok": True, "result": result}).encode()

    def texts(self):
        return [p["text"] for name, p in self.sent if name == "sendMessage"]

    def pictures(self):
        return [p for name, p in self.sent if name == "sendPhoto"]

    def answers(self):
        return [p.get("text") for name, p in self.sent if name == "answerCallbackQuery"]

    def keyboards(self):
        return [p["reply_markup"]["inline_keyboard"] for _, p in self.sent if "reply_markup" in p]


def message(n, user=7, chat_type="private", language=None, **content):
    return {"update_id": n, "message": {
        "message_id": n, "date": 0, "chat": {"id": user, "type": chat_type},
        "from": {"id": user, "is_bot": False, "first_name": "A", "username": "ale", "language_code": language},
        **content}}


def photo(**more):
    return {"photo": [{"file_id": "f", "file_unique_id": "u", "width": 1200, "height": 900, "file_size": 1000}], **more}


def command(n, text, **kwargs):
    entity = {"type": "bot_command", "offset": 0, "length": len(text.split()[0])}
    return message(n, text=text, entities=[entity], **kwargs)


def tap(n, message_id, data, **kwargs):
    source = message(message_id, **kwargs)["message"]
    user = source.pop("from")
    source["date"] = 1
    return {"update_id": n, "callback_query": {"id": str(n), "from": user, "message": source,
                                              "chat_instance": "chat", "data": data}}


def talk(config, agent, *batches, server=None):
    """Delivers the updates: those of one batch arrive together. Returns the fake Telegram and the bot."""
    fake = FakeTelegram()

    async def run():
        builder = Application.builder().request(fake).get_updates_request(fake)
        app = telegram.build_application(config, agent, builder, server=server)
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


@pytest.mark.parametrize("language, ui", [(None, EN), ("it-IT", IT)])
def test_commands_are_local_even_without_quota(language, ui):
    commands = ["/start", "/help@mematore_test_bot", "/examples", "/reset", "/limits", "/oops", "/help@other_bot"]
    fake, bot = talk(Config("123:test", daily_limit=0), None,
                     *[[command(i, text, language=language)] for i, text in enumerate(commands, 1)])
    assert fake.texts() == [ui.hello, ui.help.format(turns=MAX_TURNS, photos=MAX_PHOTOS), ui.examples, ui.reset,
                            ui.limits.format(remaining=0, limit=0, offset=bot.limit.reset_offset()), ui.unknown_command]
    assert not bot.chats[7].history


def test_private_command_menus():
    fake = FakeTelegram()

    async def register():
        builder = Application.builder().request(fake).get_updates_request(fake)
        async with telegram.build_application(Config("123:test"), None, builder) as app:
            await telegram.register_commands(app.bot)

    asyncio.run(register())
    assert [name for name, _ in fake.sent] == ["setMyCommands", "setMyCommands"]
    for (_, params), (language, ui) in zip(fake.sent, [(None, EN), ("it", IT)]):
        assert params.get("language_code") == language
        assert params["scope"] == {"type": "all_private_chats"}
        assert [c["command"] for c in params["commands"]] == [
            "start", "help", "examples", "random", "photos", "reset", "limits", "privacy", "feedback"]
        assert [c["description"] for c in params["commands"]] == list(ui.commands.values())


@pytest.mark.parametrize("language, ui", [("it", IT), ("en", EN)])
def test_privacy_explains_the_configured_memory_without_using_the_model(language, ui):
    fake, bot = talk(Config("123:test", daily_limit=0), None, [command(1, "/privacy", language=language)])
    assert fake.texts() == [ui.privacy.format(turns=MAX_TURNS, photos=MAX_PHOTOS)]
    assert not bot.chats


def test_feedback_opens_configured_url_without_forwarding_chat():
    url = "https://example.org/contact"
    config = Config.from_env({"TELEGRAM_BOT_TOKEN": "123:test", "LLM_MODEL": "test", "FEEDBACK_URL": url})
    fake, bot = talk(config, None, [command(1, "/feedback my private report", language="it")])
    assert fake.texts() == [IT.feedback] and not bot.chats
    assert fake.keyboards() == [[[{"text": IT.feedback_button, "url": url}]]]


@pytest.mark.parametrize("url", ["http://example.org", "https://", "https://name:password@example.org"])
def test_feedback_rejects_bad_links(url):
    with pytest.raises(SystemExit, match="FEEDBACK_URL"):
        Config.from_env({"TELEGRAM_BOT_TOKEN": "123:test", "LLM_MODEL": "test", "FEEDBACK_URL": url})


def test_random_browsing_is_free_and_invent_uses_the_tapped_template(config, agent, script, toolset):
    config.daily_limit = 1
    script.steps = ["ok"]
    fake, bot = talk(config, agent, [command(1, "/random", language="it")], [tap(2, 100, "another")],
                     [tap(3, 100, "invent", language="it")], [tap(4, 101, "invent")],
                     [tap(5, 101, "pick:1")], [tap(6, 100, "random")], server=toolset)
    assert len(fake.pictures()) == 3 and fake.pictures()[0]["caption"] != fake.pictures()[1]["caption"]
    first = bot.chats[7].panels[100].templates[0][0]
    assert len(script.requests) == 1 and user_content(script.requests[0]) == [IT.invent_context.format(slug=first)]
    assert fake.texts() == ["ok", EN.limit_reached, EN.selected.format(name=fake.pictures()[1]["caption"])]
    assert fake.keyboards()[0][1][0]["text"] == IT.invent_button


def test_welcome_shortcuts_work_without_quota():
    fake, _ = talk(Config("123:test", daily_limit=0), None, [command(1, "/start", language="it")],
                   [tap(2, 100, "examples", language="it")], [tap(3, 100, "help", language="it")])
    assert [b["text"] for b in fake.keyboards()[0][0]] == [IT.examples_button, IT.help_button]
    assert fake.answers() == [None, None]
    assert fake.texts() == [IT.hello, IT.examples, IT.help.format(turns=MAX_TURNS, photos=MAX_PHOTOS)]


def test_commands_respect_access_and_chat_type():
    fake, bot = talk(Config("123:test", allowed_users=frozenset({"other"})), None,
                     [command(1, "/help", chat_type="group"), command(2, "/reset")])
    assert fake.texts() == [EN.private.format(user_id=7)]
    assert not bot.chats


def test_reset_waits_for_pending_work_and_preserves_quota(monkeypatch):
    async def ask(agent, text, turn, unseen, history):
        await asyncio.sleep(0)
        return "ok", [text]

    monkeypatch.setattr(telegram, "ask", ask)
    fake, bot = talk(Config("123:test", daily_limit=1), None,
                     [message(1, user=8, **photo())],
                     [message(2, **photo(caption="private")), command(3, "/reset"), message(4, text="next")])
    assert fake.texts() == [EN.got_photo, "ok", EN.reset, EN.limit_reached]
    chat = bot.chats[7]
    assert not chat.history and not chat.photos and not chat.unseen
    assert bot.chats[8].photos
    assert bot.limit.remaining(7) == 0


def test_quota_warnings_and_unknown_commands(monkeypatch):
    async def ask(agent, text, turn, unseen, history):
        return "ok", [text]

    monkeypatch.setattr(telegram, "ask", ask)
    fake, bot = talk(Config("123:test", daily_limit=6), None,
                     [command(1, "/oops")], [command(2, "/limits")],
                     *[[message(n, text="meme", language="it")] for n in range(3, 8)])
    assert fake.texts() == [EN.unknown_command, EN.limits.format(remaining=6, limit=6, offset=bot.limit.reset_offset()),
                            "ok\n\n" + IT.low_quota.format(remaining=5), "ok", "ok", "ok",
                            "ok\n\n" + IT.low_quota.format(remaining=1)]
    assert bot.limit.remaining(7) == 1
    assert bot.chats[7].history == ["meme"] * 5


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


def test_proposals_are_numbered_in_reply_order(config, agent, script):
    script.steps = [[("show_memes", {"slugs": ["drake", "doge"]})], "Doge or Drake?"]
    fake, bot = talk(config, agent, [message(1, text="ideas")])
    assert [name for name, _ in fake.sent] == ["sendMediaGroup", "sendMessage"]
    assert [item["caption"] for item in fake.sent[0][1]["media"]] == ["1. Doge", "2. Drake"]
    assert "doge, drake" in str(bot.chats[7].history)
    assert [b["callback_data"] for b in fake.keyboards()[0][0]] == ["pick:1", "pick:2"]


def test_selection_follows_the_original_message_and_only_the_next_request(config, agent, script):
    script.steps = ["Doge or Drake?", "Two Buttons", "done", "ok"]
    fake, bot = talk(config, agent, [message(1, text="ideas")], [message(2, text="more")],
                     [tap(3, 102, "pick:2", language="it")], [message(4, **photo())],
                     [message(5, text="scrivi ciao")], [message(6, text="altro")])
    assert fake.answers() == [None]
    assert IT.selected.format(name="Drake") in fake.texts()
    assert user_content(script.requests[2])[-1] == IT.selection_context.format(slug="drake") + "\nscrivi ciao"
    assert user_content(script.requests[3]) == ["altro"]
    assert bot.limit.remaining(7) == config.daily_limit - 4


def test_invalid_or_expired_selections_are_harmless(config, agent, script):
    script.steps = ["Drake"]
    fake, bot = talk(config, agent, [message(1, text="ideas")], [tap(2, 101, "pick:2")],
                     [tap(3, 101, "pick:1", user=8)], [tap(4, 101, "pick:1", chat_type="group")],
                     [tap(5, 101, "pick:1")], [command(6, "/reset")], [tap(7, 101, "pick:1")])
    assert fake.answers() == [EN.expired] * 3 + [None, EN.expired]
    assert not bot.chats[7].pending and not bot.chats[7].panels
    assert len(script.requests) == 1


def test_single_preview_is_a_photo(config, agent, script):
    script.steps = ["Drake"]
    fake, _ = talk(config, agent, [message(1, text="show me drake")])
    assert fake.pictures()[0]["caption"] == "1. Drake"


def test_more_pages_through_unseen_results_without_model_or_quota(config, agent, script, toolset):
    config.daily_limit = 1
    script.steps = [[("search_memes", {"query": "dogs", "english": "dogs", "language": "it"})], "Drake and Doge"]
    fake, bot = talk(config, agent, [message(1, language="it", text="cani")],
                     [tap(2, 102, "more", language="it")], [tap(3, 102, "more")], server=toolset)
    assert fake.answers() == [None, EN.expired]
    assert fake.keyboards()[0][1] == [{"text": IT.more_button, "callback_data": "more"}]
    assert len(fake.keyboards()[1]) == 1
    assert fake.texts()[-1] == "1. Buff Doge vs. Cheems\n2. Who Would Win?\n3. Two Buttons"
    assert "buff-doge-vs-cheems, who-would-win, two-buttons" in bot.chats[7].pending
    assert len(script.requests) == 2 and bot.limit.remaining(7) == 0


def test_a_meme_uses_the_reply_as_caption(config, agent, script):
    script.steps = [[("render_meme", {"slug": "drake", "texts": ["a", "b"], "layout": "boxes"})], "Ecco"]
    fake, _ = talk(config, agent, [message(1, text="drake: a, b")])
    assert [name for name, _ in fake.sent] == ["sendPhoto"]
    assert fake.pictures()[0]["caption"] == "Ecco"
    assert [b["text"] for b in fake.keyboards()[0][0]] == [EN.edit_button, EN.change_button]


@pytest.mark.parametrize("action, prompt, context", [
    ("edit", IT.edit_prompt, IT.edit_context), ("change", IT.change_prompt, IT.change_context),
])
def test_meme_edits_refer_to_the_tapped_photo(config, agent, script, action, prompt, context):
    script.steps = [[("render_meme", {"slug": "drake", "texts": ["A", "B"]})], "uno",
                    [("render_meme", {"slug": "doge", "texts": ["C"]})], "due", "ok"]
    fake, bot = talk(config, agent, [message(1, text="primo")], [message(2, text="secondo")],
                     [tap(3, 100, action, language="it")], [message(4, text="prova")])
    assert fake.answers() == [None] and fake.texts() == [prompt, "ok"]
    recipe = bot.chats[7].panels[100].recipe
    assert json.loads(recipe)["texts"] == ["A", "B"]
    assert user_content(script.requests[-1]) == [context.format(recipe=recipe) + "\nprova"]
    assert bot.limit.remaining(7) == config.daily_limit - 3


def test_long_explanation_is_kept_separate(config, agent, script):
    script.steps = [[("render_meme", {"slug": "drake"})], "a" * 1100]
    fake, _ = talk(config, agent, [message(1, text="make it")])
    assert "caption" not in fake.pictures()[0] and fake.texts() == ["a" * 1100]


def test_variant_uses_the_right_recipe_once_and_obeys_quota(config, agent, script):
    config.daily_limit = 2
    script.steps = [[("render_meme", {"slug": "drake", "texts": ["a", "b"]})], "uno",
                    [("render_meme", {"slug": "drake", "texts": ["c", "d"]})], "due"]
    fake, bot = talk(config, agent, [message(1, text="drake", language="it")],
                     [tap(2, 100, "variant", language="it"), tap(3, 100, "variant", language="it")],
                     [tap(4, 101, "variant", language="it")])
    assert fake.keyboards()[0][1] == [{"text": IT.variant_button, "callback_data": "variant"}]
    assert fake.answers() == [None, IT.busy, None]
    assert len(fake.pictures()) == 2 and fake.texts() == [IT.limit_reached]
    recipe = bot.chats[7].panels[100].recipe
    assert user_content(script.requests[2])[0] == IT.variant_context.format(recipe=recipe)
    assert json.loads(bot.chats[7].panels[101].recipe)["texts"] == ["c", "d"]
    assert len(script.requests) == 4 and bot.limit.remaining(7) == 0


def test_download_returns_exact_original_without_quota_or_model(monkeypatch):
    async def render(agent, text, turn, unseen, history):
        from bot.agent import Picture
        turn.outbox.append(Picture(original, recipe="{}"))
        return "ok", []

    original = jpeg((150, 100), "green")
    monkeypatch.setattr(telegram, "ask", render)
    fake, bot = talk(Config("123:test", daily_limit=1), None, [message(1, language="it", text="make it")],
                     [tap(2, 100, "download", user=8)], [tap(3, 100, "download")],
                     [command(4, "/reset")], [tap(5, 100, "download")])
    assert fake.keyboards()[0][2][0]["text"] == IT.download_button
    assert fake.answers() == [EN.expired, None, EN.expired]
    assert fake.documents == [("meme-100.jpg", original, "image/jpeg")]
    assert bot.limit.remaining(7) == 0 and not bot.chats[7].panels


def test_failed_variant_is_refunded_and_reset_expires_the_button(config, agent, script):
    script.steps = [[("render_meme", {"slug": "drake"})], "done"]
    fake, bot = talk(config, agent, [message(1, text="drake")], [tap(2, 100, "variant")],
                     [command(3, "/reset")], [tap(4, 100, "variant")])
    assert fake.answers() == [None, EN.expired] and fake.texts() == [EN.failed, EN.reset]
    assert bot.limit.remaining(7) == config.daily_limit - 1


def test_a_photo_alone_waits_for_what_to_do_with_it(config, agent, script, server):
    script.steps = [[("render_meme", {"slug": "drake", "images": ["photo:1"]})], "Fatto"]
    fake, bot = talk(config, agent, [message(1, **photo())], [message(2, text="mettila su drake")])
    assert fake.texts() == [EN.got_photo] and fake.pictures()[0]["caption"] == "Fatto"
    assert "photo:1" in bot.chats[7].panels[101].recipe and "base64" not in bot.chats[7].panels[101].recipe
    content = user_content(script.requests[0])
    assert content[0] == "photo:1:" and isinstance(content[1], BinaryContent) and content[2] == "mettila su drake"
    assert server.calls("render_meme")[0]["arguments"]["images"][0].startswith("data:image/webp")
    assert bot.chats[7].unseen == []


def test_photo_gallery_is_local_and_old_buttons_cannot_delete_new_uploads(monkeypatch):
    monkeypatch.setattr(telegram, "ALBUM_WAIT", 0.01)
    fake, bot = talk(Config("123:test", daily_limit=0), None,
                     [command(1, "/photos")], [message(2, **photo(media_group_id="g")),
                                              message(3, **photo(media_group_id="g"))],
                     [command(4, "/photos", language="it")], [message(5, **photo())],
                     [tap(6, 104, "forget")], [command(7, "/photos", user=8)])
    media = next(p["media"] for name, p in fake.sent if name == "sendMediaGroup")
    assert [item["caption"] for item in media] == ["Foto 1", "Foto 2"]
    assert fake.texts() == [EN.no_photos, EN.got_album.format(count=2),
                            IT.gallery.format(count=2, limit=MAX_PHOTOS, number=1), EN.got_photo, EN.no_photos]
    assert fake.answers() == [EN.old_gallery] and len(bot.chats[7].photos) == 3


def test_forget_photos_also_removes_history_previews_and_related_downloads(config, agent, script):
    script.steps = [[("render_meme", {"slug": "drake", "images": ["photo:1"]})], "done", "ok"]
    fake, bot = talk(config, agent, [message(1, **photo(caption="make it"))], [command(2, "/photos")],
                     [tap(3, 102, "forget")], [tap(4, 100, "download")], [command(5, "/photos")],
                     [message(6, text="next")], [message(7, **photo())])
    assert fake.answers() == [None, EN.expired] and not fake.documents
    assert EN.forgotten in fake.texts() and EN.no_photos in fake.texts()
    assert "make it" in str(script.requests[-1][0]) and "BinaryContent" not in str(script.requests[-1][0])
    assert list(bot.chats[7].photos) == ["photo:2"]


def test_oldest_preview_expires_with_its_photo(config, agent, script, monkeypatch):
    monkeypatch.setattr(telegram, "ALBUM_WAIT", 0.01)
    script.steps = ["ok", "done"]
    album = [message(n, **photo(media_group_id="g")) for n in range(2, 2 + MAX_PHOTOS)]
    fake, bot = talk(config, agent, [message(1, **photo(caption="my photo"))], album,
                     [message(12, text="next")])
    assert EN.photos_full.format(limit=MAX_PHOTOS) in fake.texts()
    assert "photo:1:" not in str(script.requests[-1][0])
    available = script.requests[-1][1].instructions.split("Currently available")[-1]
    assert "photo:2" in available and "photo:1" not in available
    assert len(bot.chats[7].photos) == MAX_PHOTOS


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
    fake, bot = talk(config, agent, [message(1, text="a")], [message(2, **photo(caption="b"))])
    assert fake.texts() == ["ok", EN.limit_reached]
    assert not bot.chats[7].photos


def test_quota_resets_at_midnight():
    day = date(2026, 1, 1)
    limit = DailyLimit(1, today=lambda: day)
    assert limit.take(1) and not limit.take(1)
    assert limit.remaining(1) == 0 and limit.remaining(2) == 1
    day = date(2026, 1, 2)
    assert limit.remaining(1) == 1 and limit.take(1)


def test_a_failure_of_the_model_is_said(config, agent, script):
    script.steps = []   # the model has nothing to say: it raises
    fake, bot = talk(config, agent, [message(1, text="drake")])
    assert fake.texts() == [EN.failed] and bot.chats[7].turns == []
    assert bot.limit.remaining(7) == config.daily_limit


def test_old_things_are_forgotten():
    chat = Chat()
    for n in range(MAX_PHOTOS + 2):
        chat.add_photo(n)
    assert list(chat.photos)[0] == "photo:3" and chat.unseen == list(chat.photos)
    for n in range(MAX_TURNS + 1):
        chat.remember([n])
        chat.add_panel(n, Meme(str(n), b"jpeg"))
    assert chat.history == list(range(1, MAX_TURNS + 1)) and chat.unseen == []
    assert list(chat.panels) == list(range(1, MAX_TURNS + 1))
