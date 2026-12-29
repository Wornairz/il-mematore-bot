"""The Telegram side: private chats, text and photos, no commands."""
import asyncio
import logging
from collections import defaultdict
from contextlib import asynccontextmanager, suppress

from telegram import Update
from telegram.constants import ChatAction, MessageLimit
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from .agent import Turn, ask
from .chats import Chat, DailyLimit
from .messages import messages_for
from .photos import Photo

log = logging.getLogger(__name__)

MAX_DOWNLOAD = 20 * 1024 * 1024   # the most a bot can download from Telegram
ALBUM_WAIT = 1.5                  # the photos of an album arrive one message at a time


def _messages(update):
    return messages_for(update.effective_user.language_code)


@asynccontextmanager
async def typing(chat):
    """Shows "typing..." while the answer is being prepared."""
    async def keep():
        while True:
            with suppress(Exception):   # only a hint: never worth losing the answer for
                await chat.send_action(ChatAction.TYPING)
            await asyncio.sleep(4)

    task = asyncio.create_task(keep())
    try:
        yield
    finally:
        task.cancel()


class Bot:
    def __init__(self, config, agent):
        self.config, self.agent = config, agent
        self.chats = defaultdict(Chat)
        self.limit = DailyLimit(config.daily_limit)
        self.albums = {}   # (chat, album) -> its messages so far

    async def _allowed(self, update):
        user = update.effective_user
        if self.config.allows(user.id, user.username):
            return True
        await update.effective_chat.send_message(_messages(update).private.format(user_id=user.id))
        return False

    async def start(self, update, context):
        if await self._allowed(update):
            await update.effective_chat.send_message(_messages(update).hello)

    async def unsupported(self, update, context):
        if await self._allowed(update):
            await update.effective_chat.send_message(_messages(update).unsupported)

    async def message(self, update, context):
        if not await self._allowed(update):
            return
        message = update.effective_message
        album = message.media_group_id and (message.chat_id, message.media_group_id)
        if album:
            if album in self.albums:   # the handler of the first photo takes care of all of them
                self.albums[album].append(message)
                return
            self.albums[album] = [message]
        chat = self.chats[message.chat_id]
        # Taken before anything slow, so that messages are handled in the order they were sent.
        async with chat.lock:
            messages = [message]
            if album:
                await asyncio.sleep(ALBUM_WAIT)
                messages = sorted(self.albums.pop(album), key=lambda m: m.message_id)
            try:
                await self._answer(update, chat, messages)
            except Exception:
                log.exception("Request failed")
                await update.effective_chat.send_message(_messages(update).failed)

    async def _add_photo(self, message, chat, ui):
        """Stores the picture of a message, if it has one. Returns what to tell the user when it cannot."""
        file = message.photo[-1] if message.photo else message.document
        if not file:
            return None
        if (file.file_size or 0) > MAX_DOWNLOAD:
            return ui.too_big
        data = bytes(await (await file.get_file()).download_as_bytearray())
        try:
            chat.add_photo(await asyncio.to_thread(Photo.read, data))
        except ValueError:
            return ui.bad_picture
        return None

    async def _answer(self, update, chat, messages):
        out = update.effective_chat
        ui = _messages(update)
        for message in messages:
            if problem := await self._add_photo(message, chat, ui):
                await out.send_message(problem)
                return
        text = "\n".join(t for m in messages if (t := m.text or m.caption)).strip()
        if not text:
            await out.send_message(ui.got_photo)
            return
        if not self.limit.take(update.effective_user.id):
            await out.send_message(ui.limit_reached)
            return
        turn = Turn(photos=dict(chat.photos))
        async with typing(out):
            try:
                reply, new = await ask(self.agent, text, turn, chat.unseen, chat.history)
                chat.remember(new)
            except Exception:
                log.exception("The agent failed")
                reply = ui.failed
        # Also after a failure: a meme made before it is still good.
        for picture in turn.outbox:
            await out.send_photo(picture.data, caption=picture.caption or None)
        for start in range(0, len(reply.strip()), MessageLimit.MAX_TEXT_LENGTH):
            await out.send_message(reply.strip()[start:start + MessageLimit.MAX_TEXT_LENGTH])


def build_application(config, agent, builder=None):
    builder = builder or Application.builder()
    # Concurrent, so that one slow request does not stop the other chats.
    app = builder.token(config.telegram_token).concurrent_updates(True).build()
    bot = Bot(config, agent)
    private = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    app.add_handler(CommandHandler("start", bot.start, filters=private))
    app.add_handler(MessageHandler(private & (filters.TEXT | filters.PHOTO | filters.Document.IMAGE), bot.message))
    app.add_handler(MessageHandler(private, bot.unsupported))
    app.bot_data["bot"] = bot
    return app


async def run(config, agent):
    """Receives messages until interrupted."""
    app = build_application(config, agent)
    async with app:
        await app.start()
        await app.updater.start_polling(allowed_updates=[Update.MESSAGE])
        log.info("@%s is running. Stop it with Ctrl+C.", app.bot.username)
        try:
            await asyncio.Event().wait()
        finally:
            await app.updater.stop()
            await app.stop()
