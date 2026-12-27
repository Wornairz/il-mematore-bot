import pytest

from bot.config import Config
from bot.model import build_model


@pytest.fixture(autouse=True)
def no_keys_of_the_computer(monkeypatch):
    import os
    for name in list(os.environ):
        if name.endswith(("_API_KEY", "_AUTH_TOKEN", "_BASE_URL", "_PROFILE")):
            monkeypatch.delenv(name)


@pytest.mark.parametrize("provider", ["openai", "openai-chat", "anthropic", "google", "mistral", "groq", "ollama",
                                      "deepseek"])
def test_every_provider_takes_the_same_settings(provider):
    model = build_model(f"{provider}:some-model", api_key="k", base_url="http://localhost:9/v1")
    assert model.model_name == "some-model"
    assert str(model.base_url).startswith("http://localhost:9")


@pytest.mark.parametrize("name", ["openai:some-model", "nobody:some-model", "some-model"])
def test_a_model_that_cannot_be_used_is_explained(name):
    with pytest.raises(ValueError, match="Cannot use the model") as error:
        build_model(name)
    assert "OPENAI_API_KEY" not in str(error.value)


def test_the_model_has_no_default():
    with pytest.raises(SystemExit, match="MEMATORE_MODEL"):
        Config.from_env({"TELEGRAM_BOT_TOKEN": "t"})


def test_folders_with_spaces_and_a_wrong_folder(tmp_path):
    server = tmp_path / "il mematore server"
    python = server / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.touch()
    env = {"TELEGRAM_BOT_TOKEN": "t", "MEMATORE_MODEL": "openai:m", "MEMATORE_DIR": str(server)}
    assert Config.from_env(env).server_python == str(python)
    with pytest.raises(SystemExit, match="MEMATORE_DIR"):
        Config.from_env({**env, "MEMATORE_DIR": str(tmp_path / "Il-Mematore")})
