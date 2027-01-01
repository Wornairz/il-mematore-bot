import asyncio
import base64

import pytest
from pydantic_ai.messages import TextPart, ThinkingPart, ToolCallPart, ToolReturnPart, UserPromptPart

from bot.agent import Turn, ask, _named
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
    script.steps = [[("search_memes", {"query": "drake", "english": "drake", "language": "it"})], [("show_memes", {"slugs": ["drake"]})], "Eccolo"]
    asyncio.run(ask(agent, "cerca drake", turn))
    assert [p.caption for p in turn.outbox] == ["Drake"]


def test_a_template_that_does_not_exist_is_not_shown(agent, script):
    turn = Turn()
    script.steps = [[("show_memes", {"slugs": ["drake", "invented"]})], "scusa"]
    asyncio.run(ask(agent, "cerca", turn))
    assert turn.outbox == [] and refused(script)


def proposals(agent, script, *steps):
    turn = Turn()
    script.steps = [[("search_memes", {"query": "x", "english": "x", "language": "it"})], *steps]
    _, new = asyncio.run(ask(agent, "cerca", turn))
    return turn, parts(new, UserPromptPart)[0].content[-1]


def test_templates_named_in_the_reply_are_shown_in_the_same_order(agent, script):
    turn, note = proposals(agent, script, "1. Buff Doge vs Cheems (il cane forte)\n2. **Who Would Win?**\nQuale?")
    assert [p.slug for p in turn.outbox] == ["buff-doge-vs-cheems", "who-would-win"]   # and not also "Doge"
    assert [p.caption for p in turn.outbox] == ["Buff Doge vs. Cheems", "Who Would Win?"]
    assert "buff-doge-vs-cheems, who-would-win" in note


def test_names_written_in_other_words_still_get_pictures(agent, script):
    turn, _ = proposals(agent, script, "Il cane muscoloso, oppure quello con i due bottoni rossi?")
    assert [p.slug for p in turn.outbox] == ["drake", "doge", "buff-doge-vs-cheems"]


def test_what_the_model_left_out_of_show_memes_is_added(agent, script):
    turn, _ = proposals(agent, script, [("show_memes", {"slugs": ["drake"]})], "Two Buttons, oppure Drake")
    assert [p.slug for p in turn.outbox] == ["two-buttons", "drake"]


def test_at_most_three_templates(agent, script):
    turn, _ = proposals(agent, script, "Drake, Doge, Two Buttons, Who Would Win?")
    assert [p.slug for p in turn.outbox] == ["drake", "doge", "two-buttons"]


def test_a_finished_meme_comes_alone(agent, script):
    turn, _ = proposals(agent, script, [("show_memes", {"slugs": ["drake"]})],
                        [("render_meme", {"slug": "drake"})], "Ecco il Drake")
    assert [p.slug for p in turn.outbox] == [""]


def test_repeated_proposals_share_one_album(agent, script):
    turn, _ = proposals(agent, script, [("show_memes", {"slugs": ["drake", "doge"]})],
                        [("show_memes", {"slugs": ["doge", "two-buttons", "who-would-win"]})], "Here")
    assert [p.slug for p in turn.outbox] == ["drake", "doge", "two-buttons"]


def test_templates_proposed_without_a_search_are_shown(agent, script):
    turn = Turn()
    script.steps = ["Prova Two Buttons", "Ciao! Che meme cerchi?"]
    asyncio.run(ask(agent, "un altro", turn))
    assert [p.slug for p in turn.outbox] == ["two-buttons"]
    turn = Turn()
    asyncio.run(ask(agent, "ciao", turn))
    assert turn.outbox == []


@pytest.mark.parametrize("reply, slugs", [
    ("Drake, oppure Distracted Boyfriend", ["drake-yes-no", "distracted-boyfriend"]),
    ("**Buff Doge** o il classico Doge?", ["buff-doge-vs-cheems", "doge"]),
    ("Who would win", ["who-would-win"]),
    ("I'm not sure what you mean", []),
])
def test_names_as_models_write_them(reply, slugs):
    assert _named(reply, {"drake-yes-no": "Drake Yes No", "distracted-boyfriend": "Distracted Boyfriend",
                          "doge": "Doge", "buff-doge-vs-cheems": "Buff Doge vs. Cheems",
                          "who-would-win": "Who Would Win?", "captain": "I'm the Captain Now"}) == slugs


def test_the_server_can_be_restarted_while_the_bot_runs(agent, script, toolset, server):
    script.steps = [[("search_memes", {"query": "a", "english": "a", "language": "it"})], "ok", [("search_memes", {"query": "b", "english": "b", "language": "it"})], "ok"]

    async def run():
        async with toolset:
            await ask(agent, "a", Turn())
            server.stop()
            server.start()
            await ask(agent, "b", Turn())

    asyncio.run(run())
    # "ok" is the bot looking for the memes the reply talks about.
    assert [c["arguments"]["query"] for c in server.calls("search_memes")] == ["a", "ok", "b", "ok"]
