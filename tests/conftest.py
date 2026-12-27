import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image
from pydantic_ai import models
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from bot.agent import build_agent, server_toolset
from bot.config import Config

models.ALLOW_MODEL_REQUESTS = False   # no test may call a real model


def jpeg(size=(1200, 900), color="red", fmt="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


class Script:
    """A model that does what the test says: each step is a text or a list of (tool, arguments)."""

    def __init__(self):
        self.steps = []
        self.requests = []   # (messages, info) of each call

    def __call__(self, messages, info):
        self.requests.append((list(messages), info))
        step = self.steps.pop(0)
        if isinstance(step, str):
            return ModelResponse(parts=[ThinkingPart("hmm", signature="s"), TextPart(step)])
        return ModelResponse(parts=[ThinkingPart("hmm", signature="s"), *(ToolCallPart(n, a) for n, a in step)])


class Server:
    """The fake server, started the way the real one is."""

    def __init__(self, folder):
        self.log = folder / "calls.jsonl"

    def calls(self, tool=None):
        if not self.log.exists():
            return []
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [c for c in calls if tool in (None, c["tool"])]


@pytest.fixture
def config():
    return Config(telegram_token="123:test", server_python=sys.executable,
                  server_dir=Path(__file__).parent / "fake_server")


@pytest.fixture
def server(tmp_path, monkeypatch):
    server = Server(tmp_path)
    monkeypatch.setenv("FAKE_LOG", str(server.log))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    return server


@pytest.fixture
def script():
    return Script()


@pytest.fixture
def toolset(config, server):
    return server_toolset(config)


@pytest.fixture
def agent(script, toolset):
    return build_agent(FunctionModel(script), toolset)
