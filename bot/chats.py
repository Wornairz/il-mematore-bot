"""What the bot remembers of each chat. All in memory: a restart forgets it."""
import asyncio
from datetime import date

MAX_PHOTOS = 8
MAX_TURNS = 6   # older requests are forgotten: every turn kept is paid again at each request


class Chat:
    def __init__(self):
        self.lock = asyncio.Lock()   # one request at a time
        self.photos = {}             # label -> Photo
        self.unseen = []             # labels the model has not looked at yet
        self.turns = []              # the messages of the last requests
        self._count = 0

    def add_photo(self, photo):
        self._count += 1
        label = f"photo:{self._count}"
        self.photos[label] = photo
        self.unseen.append(label)
        for old in list(self.photos)[:-MAX_PHOTOS]:
            del self.photos[old]
        self.unseen = [u for u in self.unseen if u in self.photos]
        return label

    @property
    def history(self):
        return [m for turn in self.turns for m in turn]

    def remember(self, messages):
        self.turns = [*self.turns, messages][-MAX_TURNS:]
        self.unseen = []


class DailyLimit:
    def __init__(self, limit, today=date.today):
        self.limit, self._today = limit, today
        self._used = {}   # user -> (day, requests)

    def take(self, user):
        day, used = self._used.get(user, (None, 0))
        if day != self._today():
            day, used = self._today(), 0
        if used >= self.limit:
            return False
        self._used[user] = (day, used + 1)
        return True
