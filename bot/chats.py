"""What the bot remembers of each chat. All in memory: a restart forgets it."""
import asyncio
import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from pydantic_ai import BinaryContent
from pydantic_ai.messages import ModelRequest, UserPromptPart

MAX_PHOTOS = 8
MAX_TURNS = 6   # older requests are forgotten: every turn kept is paid again at each request


@dataclass(frozen=True)
class Choices:
    templates: tuple[tuple[str, str], ...]   # (slug, name) in the order shown
    remaining: tuple[str, ...] = ()
    surprise: bool = False


@dataclass(frozen=True)
class Meme:
    recipe: str
    original: bytes = field(repr=False)

    @property
    def uses_photos(self):
        args = json.loads(self.recipe)
        return bool(args.get("extra_picture") or any(args.get("images", [])))


class Chat:
    def __init__(self):
        self.lock = asyncio.Lock()   # one request at a time
        self.reset()

    def reset(self):
        # Keep the lock: other messages may already be waiting on it.
        self.photos = {}             # label -> Photo
        self.gallery_id = None       # only the current gallery may clear photos
        self.unseen = []             # labels the model has not looked at yet
        self.turns = []              # the messages of the last requests
        self.panels: dict[int, Choices | Meme] = {}   # Telegram message ID -> recent result
        self.pending = ""            # selection to include with the next request
        self.last_random = ""
        self._count = 0

    def add_panel(self, message_id, panel):
        self.panels[message_id] = panel
        if len(self.panels) > MAX_TURNS:
            del self.panels[next(iter(self.panels))]

    def add_photo(self, photo):
        self.gallery_id = None
        self._count += 1
        label = f"photo:{self._count}"
        self.photos[label] = photo
        self.unseen.append(label)
        expired = list(self.photos)[:-MAX_PHOTOS]
        for old in expired:
            del self.photos[old]
        if expired:
            self._remove_previews(expired)
        self.unseen = [u for u in self.unseen if u in self.photos]
        return label

    def _remove_previews(self, labels):
        # ask() pairs each image with its label at the start of the user prompt.
        markers = {f"{label}:" for label in labels}
        for message in self.history:
            if not isinstance(message, ModelRequest):
                continue
            for part in message.parts:
                if isinstance(part, UserPromptPart) and isinstance(part.content, list):
                    content = part.content
                    for i in range(len(content) - 1, 0, -1):
                        if isinstance(content[i], BinaryContent) and content[i - 1] in markers:
                            del content[i - 1:i + 1]

    def forget_photos(self):
        self._remove_previews(self.photos)
        self.photos.clear()
        self.unseen.clear()
        self.gallery_id = None
        self.pending = ""
        self.panels = {mid: panel for mid, panel in self.panels.items()
                       if not isinstance(panel, Meme) or not panel.uses_photos}
        # Keep the counter so an old label cannot refer to a new photo.

    @property
    def history(self):
        return [m for turn in self.turns for m in turn]

    def remember(self, messages):
        self.turns = [*self.turns, messages][-MAX_TURNS:]
        self.unseen = []
        self.pending = ""


class DailyLimit:
    def __init__(self, limit, today=date.today):
        self.limit, self._today = limit, today
        self._used = {}   # user -> (day, requests)

    def _usage(self, user):
        today = self._today()
        day, used = self._used.get(user, (None, 0))
        return today, used if day == today else 0

    def remaining(self, user):
        _, used = self._usage(user)
        return max(0, self.limit - used)

    def reset_offset(self):
        """UTC offset at the next local midnight, including changes to daylight saving time."""
        midnight = datetime.combine(self._today() + timedelta(days=1), time.min)
        offset = midnight.astimezone().strftime("%z")
        return f"{offset[:3]}:{offset[3:]}"

    def take(self, user):
        day, used = self._usage(user)
        if used >= self.limit:
            return False
        self._used[user] = (day, used + 1)
        return True

    def refund(self, user):
        day, used = self._usage(user)
        if used:
            self._used[user] = (day, used - 1)
