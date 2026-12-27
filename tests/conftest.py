import io
import json
import os
import socket
import subprocess
import sys
import time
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
    """The fake server, listening over HTTP like the real one started with --http."""

    def __init__(self, folder):
        self.log = folder / "calls.jsonl"
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/mcp"
        self.process = None

    def start(self):
        script = Path(__file__).parent / "fake_server" / "mematore" / "server.py"
        self.process = subprocess.Popen([sys.executable, str(script), str(self.port)],
                                        env={**os.environ, "FAKE_LOG": str(self.log)},
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(200):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(0.05)
        raise RuntimeError("the fake server did not start")

    def stop(self):
        self.process.terminate()
        self.process.wait()

    def calls(self, tool=None):
        if not self.log.exists():
            return []
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [c for c in calls if tool in (None, c["tool"])]


@pytest.fixture
def server(tmp_path, monkeypatch):
    # The tests talk to this computer: a proxy would get in the way.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    server = Server(tmp_path)
    server.start()
    yield server
    server.stop()


@pytest.fixture
def config(server):
    return Config(telegram_token="123:test", server_url=server.url)


@pytest.fixture
def script():
    return Script()


@pytest.fixture
def toolset(server):
    return server_toolset(server.url)


@pytest.fixture
def agent(script, toolset):
    return build_agent(FunctionModel(script), toolset)
