"""The Telegram side: private chats, commands, text and photos."""
import asyncio
import logging
from collections import defaultdict
from contextlib import asynccontextmanager, suppress

from telegram import BotCommand, BotCommandScopeAllPrivateChats, InputMediaPhoto, Update
from telegram.constants import ChatAction, ChatType, MessageLimit
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, CallbackQueryHandler, MessageHandler, filters

from . import keyboards
from .agent import MAX_SHOWN, Turn, ask, random_picture, template_picture
from .chats import MAX_PHOTOS, MAX_TURNS, Chat, Choices, DailyLimit, Meme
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
    await send_album(out, [(p.data, c) for p, c in zip(pictures, captions)])


async def send_album(out, photos):
    if len(photos) > 1:
        media = [InputMediaPhoto(data, caption=c) for data, c in photos]
        try:
            await out.send_media_group(media)
            return
        except BadRequest:
            log.warning("Telegram rejected the album, sending individual previews", exc_info=True)
    for data, caption in photos:
        await out.send_photo(data, caption=caption)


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


async def send_reply(out, chat, ui, reply, previews=(), remaining=()):
    panel = None
    if previews:
        await send_previews(out, previews)
        panel = Choices(tuple((p.slug, p.caption) for p in previews), remaining)
        if not reply.strip():
            reply = "\n".join(f"{i}. {p.caption}" for i, p in enumerate(previews, 1))
    reply = reply.strip()
    size = MessageLimit.MAX_TEXT_LENGTH
    for start in range(0, len(reply), size):
        last = start + size >= len(reply)
        markup = keyboards.templates(ui, panel) if panel and last else None
        sent = await out.send_message(reply[start:start + size], reply_markup=markup)
        if markup:
            chat.add_panel(sent.message_id, panel)


class Bot:
    def __init__(self, config, agent, server):
        self.config, self.agent, self.server = config, agent, server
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
        elif name in ("reset", "random", "photos"):
            chat = self.chats[out.id]
            async with chat.lock:
                if name == "reset":
                    chat.reset()
                    await out.send_message(ui.reset)
                elif name == "photos":
                    await self._photos(out, chat, ui)
                else:
                    await self._random(out, chat, ui)
            return
        else:
            reply = ui.unknown_command
        await out.send_message(reply, reply_markup=keyboards.welcome(ui) if name == "start" else None)

    async def callback(self, update, context):
        query = update.callback_query
        out, user = update.effective_chat, update.effective_user
        ui = _messages(update)
        if (not out or out.type != ChatType.PRIVATE or out.id != user.id
                or not self.config.allows(user.id, user.username)):
            await query.answer(ui.expired)
            return
        if query.data in ("help", "examples"):
            await query.answer()
            reply = ui.examples if query.data == "examples" else ui.help.format(turns=MAX_TURNS, photos=MAX_PHOTOS)
            await out.send_message(reply)
            return
        chat = self.chats[out.id]
        if chat.lock.locked():
            await query.answer(ui.busy)
            return
        async with chat.lock:
            panel = chat.panels.get(query.message.message_id)
            try:
                if query.data == "forget":
                    if query.message.message_id != chat.gallery_id:
                        await query.answer(ui.old_gallery)
                        return
                    await query.answer()
                    chat.forget_photos()
                    await out.send_message(ui.forgotten)
                elif query.data == "random":
                    await query.answer()
                    await self._random(out, chat, ui)
                elif isinstance(panel, Choices):
                    await self._choose(query, out, chat, ui, panel)
                elif isinstance(panel, Meme):
                    await self._meme_action(query, out, chat, ui, panel)
                else:
                    await query.answer(ui.expired)
            except Exception:
                log.exception("Button action failed")
                await out.send_message(ui.failed)

    async def _photos(self, out, chat, ui):
        if not chat.photos:
            await out.send_message(ui.no_photos)
            return
        previews = [(photo.preview, ui.photo_label.format(number=label.split(":")[1]))
                    for label, photo in chat.photos.items()]
        await send_album(out, previews)
        first = next(iter(chat.photos)).split(":")[1]
        text = ui.gallery.format(count=len(previews), limit=MAX_PHOTOS, number=first)
        sent = await out.send_message(text, reply_markup=keyboards.gallery(ui))
        chat.gallery_id = sent.message_id

    async def _random(self, out, chat, ui):
        try:
            async with typing(out):
                picture = await random_picture(self.server, chat.last_random)
        except Exception:
            log.exception("Random template lookup failed")
            await out.send_message(ui.failed)
            return
        if not picture:
            await out.send_message(ui.no_template)
            return
        sent = await out.send_photo(picture.data, caption=picture.caption, reply_markup=keyboards.surprise(ui))
        chat.add_panel(sent.message_id, Choices(((picture.slug, picture.caption),), surprise=True))
        chat.last_random = picture.slug
        chat.pending = ui.page_context.format(slugs=picture.slug)

    async def _choose(self, query, out, chat, ui, panel):
        if panel.surprise and query.data == "another":
            await query.answer()
            await self._random(out, chat, ui)
            return
        if panel.surprise and query.data == "invent":
            await query.answer()
            text = ui.invent_context.format(slug=panel.templates[0][0])
            await self._generate(out, query.from_user.id, chat, ui, text)
            return
        if query.data == "more" and panel.remaining:
            await query.answer()
            async with typing(out):
                pictures = [await template_picture(self.server, slug) for slug in panel.remaining[:MAX_SHOWN]]
            await send_reply(out, chat, ui, "", pictures, panel.remaining[MAX_SHOWN:])
            chat.pending = ui.page_context.format(slugs=", ".join(p.slug for p in pictures))
            previous = Choices(panel.templates)
            if query.message.message_id in chat.panels:
                chat.panels[query.message.message_id] = previous
            with suppress(TelegramError):
                await query.edit_message_reply_markup(reply_markup=keyboards.templates(ui, previous))
            return
        for i, (slug, name) in enumerate(panel.templates, 1):
            if query.data == f"pick:{i}":
                await query.answer()
                await out.send_message(ui.selected.format(name=name))
                chat.pending = ui.selection_context.format(slug=slug)
                return
        await query.answer(ui.expired)

    async def _meme_action(self, query, out, chat, ui, panel):
        if query.data == "download":
            await query.answer()
            message_id = query.message.message_id
            await out.send_document(panel.original, filename=f"meme-{message_id}.jpg", reply_to_message_id=message_id)
            return
        if query.data == "variant":
            await query.answer()
            await self._generate(out, query.from_user.id, chat, ui, ui.variant_context.format(recipe=panel.recipe))
            return
        if query.data == "edit":
            prompt, context = ui.edit_prompt, ui.edit_context
        elif query.data == "change":
            prompt, context = ui.change_prompt, ui.change_context
        else:
            await query.answer(ui.expired)
            return
        await query.answer()
        await out.send_message(prompt, reply_to_message_id=query.message.message_id)
        chat.pending = context.format(recipe=panel.recipe)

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
        before = len(chat.photos)
        for message in messages:
            if problem := await self._add_photo(message, chat, ui):
                await out.send_message(problem)
                return
        if before + len(messages) > MAX_PHOTOS and any(m.photo or m.document for m in messages):
            await out.send_message(ui.photos_full.format(limit=MAX_PHOTOS))
        if not text:
            await out.send_message(ui.got_photo if len(messages) == 1 else ui.got_album.format(count=len(messages)))
            return
        if chat.pending:
            text = f"{chat.pending}\n{text}"
        await self._generate(out, user, chat, ui, text)

    async def _generate(self, out, user, chat, ui, text):
        """One model request, whether started by a message or an inline button."""
        if not self.limit.take(user):
            await out.send_message(ui.limit_reached)
            return
        turn = Turn(photos=dict(chat.photos))
        async with typing(out):
            try:
                reply, new = await ask(self.agent, text, turn, chat.unseen, chat.history)
                chat.remember(new)
            except Exception:
                log.exception("The agent failed")
                turn.outbox = [p for p in turn.outbox if not p.slug]
                if not turn.outbox:
                    self.limit.refund(user)
                reply = ui.failed
            else:
                remaining = self.limit.remaining(user)
                if remaining in (1, 5) and remaining < self.limit.limit:
                    reply = f"{reply.strip()}\n\n{ui.low_quota.format(remaining=remaining)}"
        # Also after a failure: a meme made before it is still good.
        finished = [p for p in turn.outbox if not p.slug]
        for picture in finished:
            caption = None
            if len(finished) == 1 and len(reply.strip()) <= MessageLimit.CAPTION_LENGTH:
                caption, reply = reply.strip() or None, ""
            sent = await out.send_photo(picture.data, caption=caption, reply_markup=keyboards.meme(ui))
            chat.add_panel(sent.message_id, Meme(picture.recipe, picture.data))
        previews = [p for p in turn.outbox if p.slug]
        alternatives = ()
        if previews and self.server and turn.searches:
            shown = {p.slug for p in previews}
            alternatives = tuple(slug for slug in turn.searches[-1] if slug not in shown)
        await send_reply(out, chat, ui, reply, previews, alternatives)


def build_application(config, agent, builder=None, *, server=None):
    builder = builder or Application.builder()
    # Concurrent, so that one slow request does not stop the other chats.
    app = builder.token(config.telegram_token).concurrent_updates(True).build()
    bot = Bot(config, agent, server)
    private = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    app.add_handler(CallbackQueryHandler(bot.callback))
    app.add_handler(MessageHandler(private & filters.COMMAND, bot.command))
    app.add_handler(MessageHandler(private & (filters.TEXT | filters.PHOTO | filters.Document.IMAGE), bot.message))
    app.add_handler(MessageHandler(private, bot.unsupported))
    app.bot_data["bot"] = bot
    return app


async def run(config, agent, server):
    """Receives messages until interrupted."""
    app = build_application(config, agent, server=server)
    async with app:
        await register_commands(app.bot)
        await app.start()
        await app.updater.start_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY])
        log.info("@%s is running. Stop it with Ctrl+C.", app.bot.username)
        try:
            await asyncio.Event().wait()
        finally:
            await app.updater.stop()
            await app.stop()
