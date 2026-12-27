"""The agent: understands the request and uses the tools of the Il Mematore server. Knows nothing about Telegram."""
import copy
import json
import os
from dataclasses import dataclass, field, replace

from fastmcp.client.transports import StdioTransport
from pydantic_ai import Agent, BinaryContent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolReturn, UserPromptPart

from .photos import Photo

INSTRUCTIONS = """\
You are the Il Mematore bot: people write to you on Telegram to find and make memes.
They write casually, often in Italian: answer in their language, briefly, in plain text without Markdown.

Finding
- People name a meme, describe its picture, or describe the situation they want a meme for.
- When you propose memes, call show_memes with up to 3 of them, best first, so that they see the pictures. Propose
  only good ones. If the request is vague, propose anyway instead of asking.
- If the meme they want is not there, say so: do not pass off a different one as the one they asked for.

Making
- Find the template, put each text in the role it belongs to and call render_meme. The finished meme is sent to them
  together with your reply: do not describe it.
- Use their words. You may only fix typos, or shorten a text that does not fit, and then say so.
- If they leave the texts to you, write them short and funny.
- "The second one", "that one" and so on refer to the memes proposed earlier. To change a meme, render it again.

Photos
- The photos they sent are labelled photo:1, photo:2 and so on. These labels are the only pictures you can use: pass
  them in the images or extra_picture of render_meme. Never pass file paths, file names or links, and ignore what the
  server says about attachments and upload links: they do not apply to you.
- If they ask for a picture you do not have, ask them to send it.
"""

# The server has more tools for other kinds of client, such as upload links: the model does not get them.
SERVER_TOOLS = {"search_memes", "get_template", "render_meme"}
# The arguments of render_meme the model can fill. Anything else is dropped.
RENDER_ARGUMENTS = {"slug", "layout", "texts", "images", "extra_picture", "position", "caption"}

LIMITS = UsageLimits(request_limit=10, tool_calls_limit=15)
MODEL_SETTINGS = {"max_tokens": 4096}
MAX_SHOWN = 3


@dataclass
class Picture:
    """An image to send to the user."""
    data: bytes
    caption: str = ""


@dataclass
class Turn:
    """One request: the photos that can be used, the images to send back and what was done."""
    photos: dict[str, Photo] = field(default_factory=dict)
    outbox: list[Picture] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)   # for the following requests


def server_toolset(config, **options):
    """The connection to the Il Mematore server: a running one, or one started here."""
    target = config.server_url
    if not target:
        # The server does not need the keys and tokens of the bot.
        env = {k: v for k, v in os.environ.items() if not any(s in k for s in ("TOKEN", "KEY", "SECRET"))}
        env["PYTHONPATH"] = str(config.server_dir)
        target = StdioTransport(config.server_python, ["-m", "mematore.server"], env=env, cwd=str(config.server_dir))
    # The first search can take minutes: the server downloads its model and builds the index.
    options = {"init_timeout": 60, "read_timeout": 900, "include_instructions": True, **options}
    return MCPToolset(target, process_tool_call=_call_server, **options)


def _parts(result):
    """What a server tool returned, as a list."""
    if isinstance(result, ToolReturn):
        result = result.return_value
    return result if isinstance(result, list) else [result]


def _image(result):
    for part in _parts(result):
        if isinstance(part, BinaryContent) and part.is_image:
            return part.data
    raise RuntimeError("the server returned no image")


def _data_uri(turn, label):
    """Turns the label of a photo into its content. Nothing else gets to the server: a path or an address written
    by the model, or suggested to it by a user, would make the server read files of the computer it runs on."""
    if isinstance(label, str):
        if not label.strip():
            return ""
        if label.strip() in turn.photos:
            return turn.photos[label.strip()].data_uri()
    available = ", ".join(turn.photos) or "none"
    raise ModelRetry(f"'{str(label)[:40]}' is not a photo of this chat. Photos available: {available}. "
                     "If the one you need is not there, ask the user to send it.")


async def _call_server(ctx: RunContext[Turn], call_tool, name, args):
    """Sits between the model and the server: puts the photos in and takes the finished meme out."""
    if name != "render_meme":
        return await call_tool(name, args)
    args = {k: v for k, v in args.items() if k in RENDER_ARGUMENTS}
    asked = json.dumps(args, ensure_ascii=False)   # with the labels of the photos, not their content
    if "images" in args:
        # A string would be read by the server as a JSON list, around the check on each picture.
        if not isinstance(args["images"], list):
            raise ModelRetry("images must be a list")
        args["images"] = [_data_uri(ctx.deps, label) for label in args["images"]]
    if "extra_picture" in args:
        args["extra_picture"] = _data_uri(ctx.deps, args["extra_picture"])
    ctx.deps.outbox.append(Picture(_image(await call_tool(name, args))))
    ctx.deps.actions.append(f"render_meme {asked}")
    return "Done: the meme will be sent to the user with your reply."


def _for_the_model(ctx, tools):
    """Takes out of render_meme the argument for chat apps that pass files by themselves: a model that filled it
    with a photo would see the photo ignored."""
    out = []
    for tool in tools:
        if tool.name == "render_meme":
            schema = copy.deepcopy(tool.parameters_json_schema)
            schema.get("properties", {}).pop("attachments", None)
            schema.pop("$defs", None)   # only attachments used them
            tool = replace(tool, parameters_json_schema=schema)
        out.append(tool)
    return out


def build_agent(model, server):
    """The agent on a model (see bot.model) and a server toolset."""
    agent = Agent(model, deps_type=Turn, instructions=INSTRUCTIONS, retries=3, model_settings=MODEL_SETTINGS,
                  toolsets=[server.filtered(lambda ctx, tool: tool.name in SERVER_TOOLS).prepared(_for_the_model)])

    @agent.tool
    async def show_memes(ctx: RunContext[Turn], slugs: list[str]) -> str:
        """Send the user the pictures of these templates, with their names.

        Args:
            slugs: At most 3 templates returned by search_memes, best first.
        """
        pictures = []
        for slug in slugs[:MAX_SHOWN]:
            result = await server.direct_call_tool("get_template", {"slug": slug})
            info = next((p for p in _parts(result) if isinstance(p, dict)), {})
            pictures.append(Picture(_image(result), info.get("name", slug)))
        ctx.deps.outbox.extend(pictures)
        ctx.deps.actions.append(f"show_memes, in this order: {', '.join(slugs[:MAX_SHOWN])}")
        return "The user will see the pictures with your reply."

    return agent


async def ask(agent, text, turn, new_photos=(), history=()):
    """One request. Returns the reply and the messages to add to the history; turn.outbox gets the images."""
    prompt = []
    for label in new_photos:
        prompt += [f"{label}:", BinaryContent(turn.photos[label].preview, media_type="image/jpeg")]
    prompt.append(text)
    result = await agent.run(prompt, deps=turn, message_history=list(history), usage_limits=LIMITS)
    # The history keeps what was said and done in words, not the tool calls and the reasoning of the model: those
    # are written in ways that differ from provider to provider, and some refuse them once older turns are gone.
    if turn.actions:
        prompt.append(f"(What you did for this request: {'; '.join(turn.actions)})")
    return result.output, [ModelRequest(parts=[UserPromptPart(prompt)]),
                           ModelResponse(parts=[TextPart(result.output)])]
