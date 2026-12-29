"""Settings, from the environment (and the .env file)."""
import os
from dataclasses import dataclass
from urllib.parse import urlsplit


DEFAULT_URL = "http://127.0.0.1:8000/mcp"   # where the server listens when started with --http


@dataclass
class Config:
    telegram_token: str
    model: str = ""               # "provider:model"
    api_key: str = ""
    base_url: str = ""            # for a server of your own, or compatible with a provider's API
    server_url: str = DEFAULT_URL   # the Il Mematore server
    allowed_users: frozenset[str] = frozenset()   # ids or usernames, lowercase; empty means everybody
    daily_limit: int = 50
    feedback_url: str = "https://github.com/Wornairz/il-mematore-bot/issues/new"

    @classmethod
    def from_env(cls, env=os.environ):
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (see .env.example)")
        model = env.get("LLM_MODEL", "").strip()
        if not model:
            raise SystemExit('Set LLM_MODEL in .env, as "provider:model" (see .env.example)')
        base_url = env.get("LLM_BASE_URL", "").strip()
        server_url = env.get("MCP_SERVER_URL", "").strip() or DEFAULT_URL
        for name, url in (("LLM_BASE_URL", base_url), ("MCP_SERVER_URL", server_url)):
            if url and not url.startswith(("http://", "https://")):
                raise SystemExit(f"{name} must be a whole address, starting with http:// or https://")
        users = (u.strip().lstrip("@").lower() for u in env.get("ALLOWED_USERS", "").split(","))
        feedback = env.get("FEEDBACK_URL", "").strip() or cls.feedback_url
        try:
            url = urlsplit(feedback)
            if url.scheme != "https" or not url.hostname or url.username is not None or any(c.isspace() for c in feedback):
                raise ValueError
        except ValueError:
            raise SystemExit("FEEDBACK_URL must be an HTTPS address without credentials") from None
        return cls(telegram_token=token, model=model, api_key=env.get("LLM_API_KEY", "").strip(),
                   base_url=base_url, server_url=server_url,
                   allowed_users=frozenset(u for u in users if u),
                   daily_limit=int(env.get("DAILY_LIMIT") or cls.daily_limit), feedback_url=feedback)

    def allows(self, user_id, username):
        if not self.allowed_users:
            return True
        return str(user_id) in self.allowed_users or (username or "").lower() in self.allowed_users
