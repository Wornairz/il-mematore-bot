"""Settings, from the environment (and the .env file)."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    telegram_token: str
    model: str = ""               # "provider:model"
    api_key: str = ""
    base_url: str = ""            # for a server of your own, or compatible with a provider's API
    server_url: str = ""          # a running server; if empty, the bot starts one:
    server_dir: Path = Path("../il-mematore-server")
    server_python: str = ""
    allowed_users: frozenset[str] = frozenset()   # ids or usernames, lowercase; empty means everybody
    daily_limit: int = 50

    @classmethod
    def from_env(cls, env=os.environ):
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (see .env.example)")
        model = env.get("MEMATORE_MODEL", "").strip()
        if not model:
            raise SystemExit('Set MEMATORE_MODEL in .env, as "provider:model" (see .env.example)')
        users = (u.strip().lstrip("@").lower() for u in env.get("ALLOWED_USERS", "").split(","))
        folder = Path(env.get("MEMATORE_DIR") or cls.server_dir).expanduser().resolve()
        url = env.get("MEMATORE_URL", "").strip()
        python = env.get("MEMATORE_PYTHON", "").strip()
        if not url:
            if not folder.is_dir():
                raise SystemExit(f"There is no folder {folder}: set MEMATORE_DIR in .env")
            # Windows keeps the interpreter somewhere else.
            bin_python = "Scripts/python.exe" if os.name == "nt" else "bin/python"
            # Not resolved: the python of a virtual environment is a link, and following it leaves the environment.
            python = str(Path(python).expanduser().absolute()) if python else str(folder / ".venv" / bin_python)
            if not Path(python).is_file():
                raise SystemExit(f"There is no Python at {python}: set MEMATORE_DIR or MEMATORE_PYTHON in .env")
        return cls(telegram_token=token, model=model, api_key=env.get("MEMATORE_API_KEY", "").strip(),
                   base_url=env.get("MEMATORE_BASE_URL", "").strip(), server_url=url,
                   server_dir=folder, server_python=python, allowed_users=frozenset(u for u in users if u),
                   daily_limit=int(env.get("DAILY_LIMIT") or cls.daily_limit))

    def allows(self, user_id, username):
        if not self.allowed_users:
            return True
        return str(user_id) in self.allowed_users or (username or "").lower() in self.allowed_users
