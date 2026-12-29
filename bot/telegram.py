"""The Telegram side: private chats, commands, text and photos."""
import asyncio
import logging
from collections import defaultdict
from contextlib import asynccontextmanager, suppress

from telegram import BotCommand, BotCommandScopeAllPrivateChats, InputMediaPhoto, Update
from telegram.constants import ChatAction, MessageLimit
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, MessageHandler, filters

from .agent import Turn, ask
from .chats import MAX_PHOTOS, MAX_TURNS, Chat, DailyLimit
from .messages import EN, IT, messages_for
from .photos import Photo

log = logging.getLogger(__name__)

MAX_DOWNLOAD = 20 * 1024 * 1024   # the most a bot can download from Telegram
ALBUM_WAIT = 1.5                  # the photos of an album arrive one message at a time


def _messages(update):
    return messages_for(update.effective_user.language_code)


async def register_commands(bot):
    for language, ui in ((None, EN), ("it", IT)):
        commands = [BotCommand(name, description) for name, description in ui.commands.items()]
        try:
            await bot.set_my_commands(commands, scope=BotCommandScopeAllPrivateChats(), language_code=language)
        except TelegramError:
            # Commands still work by typing them if Telegram cannot update the menu.
            log.exception("Could not register the %s command menu", language or "default")


async def send_previews(out, pictures):
    """Keep the same order and numbers in the album and the conversation."""
    captions = [f"{i}. {p.caption}" for i, p in enumerate(pictures, 1)]
    if len(pictures) > 1:
        media = [InputMediaPhoto(p.data, caption=c) for p, c in zip(pictures, captions)]
        try:
            await out.send_media_group(media)
            return
        except BadRequest:
            log.warning("Telegram rejected the album, sending individual previews", exc_info=True)
    for picture, caption in zip(pictures, captions):
        await out.send_photo(picture.data, caption=caption)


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

    async def command(self, update, context):
        name, _, target = update.effective_message.text.split()[0][1:].lower().partition("@")
        if target and target != context.bot.username.lower():
            return
        if not await self._allowed(update):
            return
        ui = _messages(update)
        out = update.effective_chat
        if name == "start":
            reply = ui.hello
        elif name == "help":
            reply = ui.help.format(turns=MAX_TURNS, photos=MAX_PHOTOS)
        elif name == "examples":
            reply = ui.examples
        elif name == "limits":
            reply = ui.limits.format(remaining=self.limit.remaining(update.effective_user.id),
                                     limit=self.limit.limit, offset=self.limit.reset_offset())
        elif name == "reset":
            chat = self.chats[out.id]
            async with chat.lock:
                chat.reset()
                await out.send_message(ui.reset)
            return
        else:
            reply = ui.unknown_command
        await out.send_message(reply)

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
        user = update.effective_user.id
        text = "\n".join(t for m in messages if (t := m.text or m.caption)).strip()
        if text and not self.limit.remaining(user):
            await out.send_message(ui.limit_reached)
            return
        for message in messages:
            if problem := await self._add_photo(message, chat, ui):
                await out.send_message(problem)
                return
        if not text:
            await out.send_message(ui.got_photo)
            return
        self.limit.take(user)
        turn = Turn(photos=dict(chat.photos))
        async with typing(out):
            try:
                reply, new = await ask(self.agent, text, turn, chat.unseen, chat.history)
                chat.remember(new)
            except Exception:
                log.exception("The agent failed")
                if not turn.outbox:
                    self.limit.refund(user)
                reply = ui.failed
            else:
                remaining = self.limit.remaining(user)
                if remaining in (1, 5) and remaining < self.limit.limit:
                    reply = f"{reply.strip()}\n\n{ui.low_quota.format(remaining=remaining)}"
        # Also after a failure: a meme made before it is still good.
        if previews := [p for p in turn.outbox if p.slug]:
            await send_previews(out, previews)
        for picture in turn.outbox:
            if not picture.slug:
                await out.send_photo(picture.data)
        for start in range(0, len(reply.strip()), MessageLimit.MAX_TEXT_LENGTH):
            await out.send_message(reply.strip()[start:start + MessageLimit.MAX_TEXT_LENGTH])


def build_application(config, agent, builder=None):
    builder = builder or Application.builder()
    # Concurrent, so that one slow request does not stop the other chats.
    app = builder.token(config.telegram_token).concurrent_updates(True).build()
    bot = Bot(config, agent)
    private = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    app.add_handler(MessageHandler(private & filters.COMMAND, bot.command))
    app.add_handler(MessageHandler(private & (filters.TEXT | filters.PHOTO | filters.Document.IMAGE), bot.message))
    app.add_handler(MessageHandler(private, bot.unsupported))
    app.bot_data["bot"] = bot
    return app


async def run(config, agent):
    """Receives messages until interrupted."""
    app = build_application(config, agent)
    async with app:
        await register_commands(app.bot)
        await app.start()
        await app.updater.start_polling(allowed_updates=[Update.MESSAGE])
        log.info("@%s is running. Stop it with Ctrl+C.", app.bot.username)
        try:
            await asyncio.Event().wait()
        finally:
            await app.updater.stop()
            await app.stop()
