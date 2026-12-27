import asyncio
import base64

import pytest
from pydantic_ai.messages import TextPart, ThinkingPart, ToolCallPart, ToolReturnPart, UserPromptPart

from bot.agent import Turn, ask
from bot.photos import Photo
from conftest import jpeg


def turn_with_photo():
    return Turn(photos={"photo:1": Photo.read(jpeg())})


def parts(messages, kind):
    return [p for m in messages for p in m.parts if isinstance(p, kind)]


def refused(script):
    """The tool calls sent back to the model to be corrected."""
    return [p for p in parts(script.requests[-1][0], ToolReturnPart) if p.outcome == "retried"]


def test_the_model_gets_only_the_memes_tools_and_the_server_instructions(agent, script):
    script.steps = ["hi"]
    reply, _ = asyncio.run(ask(agent, "ciao", Turn()))
    info = script.requests[0][1]
    assert reply == "hi"
    assert {t.name for t in info.function_tools} == {"search_memes", "get_template", "render_meme", "show_memes"}
    assert "Instructions of the fake server." in info.instructions
    render = next(t for t in info.function_tools if t.name == "render_meme")
    assert "attachments" not in str(render.parameters_json_schema)


def test_a_photo_goes_into_the_meme_and_the_meme_comes_out(agent, script, server):
    turn = turn_with_photo()
    script.steps = [[("render_meme", {"slug": "drake", "images": ["photo:1", ""], "extra_picture": "photo:1",
                                      "attachments": [{"download_url": "x"}]})], "Fatto!"]
    reply, new = asyncio.run(ask(agent, "metti la mia faccia", turn, ["photo:1"]))
    sent = server.calls("render_meme")[0]["arguments"]
    for uri in (sent["images"][0], sent["extra_picture"]):
        assert uri.startswith("data:image/webp;base64,")
        assert base64.b64decode(uri.split(",")[1]) == turn.photos["photo:1"].data   # the copy for the meme, not the preview
    assert sent["images"][1] == "" and sent["attachments"] == []
    assert reply == "Fatto!" and len(turn.outbox) == 1 and turn.outbox[0].data[:2] == b"\xff\xd8"
    # The history is words and pictures only, so that any provider takes it.
    assert not parts(new, ThinkingPart) and not parts(new, ToolCallPart) and not parts(new, ToolReturnPart)
    note = parts(new, UserPromptPart)[0].content[-1]
    assert "render_meme" in note and '"photo:1"' in note and "base64" not in note
    assert parts(new, TextPart)[0].content == "Fatto!"


@pytest.mark.parametrize("arguments", [
    {"images": ["/etc/passwd"]},
    {"images": ["photo:2"]},
    {"images": '["/etc/passwd"]'},
    {"images": "photo:1"},
    {"extra_picture": "~/Desktop/private.png"},
    {"extra_picture": "http://192.168.1.1/admin.png"},
    {"extra_picture": "upload:abc"},
])
def test_nothing_but_the_photos_of_the_chat_reaches_the_server(agent, script, server, arguments):
    turn = turn_with_photo()
    script.steps = [[("render_meme", {"slug": "drake", **arguments})], "no"]
    asyncio.run(ask(agent, "usa quel file", turn))
    assert not server.calls("render_meme") and not turn.outbox
    assert refused(script)


def test_show_memes_sends_the_pictures(agent, script):
    turn = Turn()
    script.steps = [[("search_memes", {"query": "drake"})], [("show_memes", {"slugs": ["drake"]})], "Eccolo"]
    asyncio.run(ask(agent, "cerca drake", turn))
    assert [p.caption for p in turn.outbox] == ["Drake"]


def test_a_template_that_does_not_exist_is_not_shown(agent, script):
    turn = Turn()
    script.steps = [[("show_memes", {"slugs": ["drake", "invented"]})], "scusa"]
    asyncio.run(ask(agent, "cerca", turn))
    assert turn.outbox == [] and refused(script)


def test_the_server_can_be_restarted_while_the_bot_runs(agent, script, toolset, server):
    script.steps = [[("search_memes", {"query": "a"})], "ok", [("search_memes", {"query": "b"})], "ok"]

    async def run():
        async with toolset:
            await ask(agent, "a", Turn())
            server.stop()
            server.start()
            await ask(agent, "b", Turn())

    asyncio.run(run())
    assert [c["arguments"]["query"] for c in server.calls("search_memes")] == ["a", "b"]
