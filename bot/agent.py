"""The agent: understands the request and uses the tools of the Il Mematore server. Knows nothing about Telegram."""
import copy
import json
import logging
import random
import re
from dataclasses import dataclass, field, replace

from pydantic_ai import Agent, BinaryContent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolReturn, UserPromptPart

from .photos import Photo

log = logging.getLogger(__name__)

INSTRUCTIONS = """\
You are the Il Mematore bot: people write to you on Telegram to find and make memes.
They write casually, often in Italian: answer in their language, briefly, in plain text without Markdown.

Finding
- People name a meme, describe its picture, or describe the situation they want a meme for.
- When you propose memes, call show_memes with up to 3 of them, best first, so that they see the pictures. Propose
  only good ones. If the request is vague, propose anyway instead of asking. In your reply, name them exactly as
  search_memes does.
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
    slug: str = ""     # of a proposed template; empty for a finished meme
    recipe: str = ""   # arguments of a finished meme, with labels instead of photos


@dataclass
class Turn:
    """One request: the photos that can be used, the images to send back and what was done."""
    photos: dict[str, Photo] = field(default_factory=dict)
    stage: str = "start"
    outbox: list[Picture] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)   # for the following requests
    searches: list[dict[str, str]] = field(default_factory=list)   # what each one found: slug -> name, best first


def server_toolset(url, **options):
    """The connection to the Il Mematore server at that address."""
    # The first search can take minutes: the server downloads its model and builds the index.
    options = {"init_timeout": 60, "read_timeout": 900, "include_instructions": True, **options}
    return MCPToolset(url, process_tool_call=_call_server, **options)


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
    if name == "search_memes":
        ctx.deps.stage = "search"
        result = await call_tool(name, args)
        ctx.deps.searches.append(_templates(result))
        return result
    if name != "render_meme":
        return await call_tool(name, args)
    ctx.deps.stage = "render"
    args = {k: v for k, v in args.items() if k in RENDER_ARGUMENTS}
    asked = json.dumps(args, ensure_ascii=False)   # with the labels of the photos, not their content
    if "images" in args:
        # A string would be read by the server as a JSON list, around the check on each picture.
        if not isinstance(args["images"], list):
            raise ModelRetry("images must be a list")
        args["images"] = [_data_uri(ctx.deps, label) for label in args["images"]]
    if "extra_picture" in args:
        args["extra_picture"] = _data_uri(ctx.deps, args["extra_picture"])
    ctx.deps.outbox.append(Picture(_image(await call_tool(name, args)), recipe=asked))
    ctx.deps.actions.append(f"render_meme {asked}")
    return "Done: the meme will be sent to the user with your reply."


def _templates(result):
    """slug -> name of what search_memes returned, best first."""
    return {p["slug"]: p.get("name", p["slug"]) for p in _parts(result) if isinstance(p, dict) and "slug" in p}


def _words(text):
    return f" {' '.join(re.findall(r'[a-z0-9]+', text.lower()))} "


def _named(reply, templates):
    """The slugs of the templates the reply talks about, in the order it does. templates: slug -> name."""
    spellings = {}
    for slug, name in templates.items():
        for spelling in (_words(name), _words(slug)):
            spellings.setdefault(spelling, slug)
    for slug, name in templates.items():   # shortened, as people do: "Drake" for "Drake Yes No"
        words = _words(name).split()
        short = words[:1] if words and len(words[0]) >= 5 else words[:2]
        if len("".join(short)) >= 5:
            spellings.setdefault(f" {' '.join(short)} ", slug)
    text, at = _words(reply), {}
    # Longest first, then blanked out: "Buff Doge vs. Cheems" is not also a mention of "Doge".
    for spelling in sorted(spellings, key=len, reverse=True):
        start, slug = text.find(spelling), spellings[spelling]
        if start >= 0 and spelling.strip():
            at[slug] = min(start, at.get(slug, start))
            text = text.replace(spelling, " " + "_" * (len(spelling) - 2) + " ")
    return sorted(at, key=at.get)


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


async def random_picture(server, previous="", language=""):
    """The server exposes semantic search, not a way to enumerate the whole catalog."""
    topic = random.choice((
        "awkward silence", "unexpected success", "bad decision", "sleepy cat", "panic",
        "work meeting", "exam day", "video games", "weekend", "friendship", "growing up",
        "technology", "surprise", "small victory", "waiting forever", "food", "overthinking",
        "confused reaction", "two choices", "expectation vs reality", "procrastination",
    ))
    matches = _templates(await server.direct_call_tool(
        "search_memes", {"query": topic, "english": topic, "language": language, "n": 20}))
    if not matches:
        return None
    slug = random.choice([s for s in matches if s != previous] or list(matches))
    return await template_picture(server, slug)


async def template_picture(server, slug):
    result = await server.direct_call_tool("get_template", {"slug": slug})
    info = next((p for p in _parts(result) if isinstance(p, dict)), {})
    return Picture(_image(result), info.get("name", slug), slug)


def build_agent(model, server):
    """The agent on a model (see bot.model) and a server toolset."""
    agent = Agent(model, deps_type=Turn, instructions=INSTRUCTIONS, retries=3, model_settings=MODEL_SETTINGS,
                  toolsets=[server.filtered(lambda ctx, tool: tool.name in SERVER_TOOLS).prepared(_for_the_model)])

    @agent.instructions
    def available_photos(ctx: RunContext[Turn]) -> str:
        # A photo can outlive the conversation turn in which it was uploaded.
        labels = ", ".join(ctx.deps.photos) or "none"
        return f"Currently available photos by number: {labels}."

    @agent.output_validator
    async def show_what_is_proposed(ctx: RunContext[Turn], reply: str) -> str:
        """Whoever is proposed a template has to see it. Small models often just write the names, without calling
        show_memes: the bot adds the pictures itself."""
        turn = ctx.deps
        if finished := [p for p in turn.outbox if not p.slug]:
            turn.outbox = finished
            return reply
        # A model can call show_memes more than once in the same request.
        turn.outbox = list({p.slug: p for p in turn.outbox}.values())
        if not reply.strip():
            turn.outbox = turn.outbox[:MAX_SHOWN]
            return reply
        turn.stage = "search"
        found = {slug: name for search in turn.searches for slug, name in search.items()}
        try:   # models also propose memes they know, without searching: look for what the reply talks about
            for slug, name in _templates(await server.direct_call_tool("search_memes",
                                                                        {"query": reply, "english": reply,
                                                                         "language": "", "n": 20})).items():
                found.setdefault(slug, name)
        except Exception:
            log.exception("Could not search what the reply talks about")
        named = _named(reply, found)
        shown = {p.slug for p in turn.outbox}
        # Names written in other words cannot be recognised: then the best results of the model's last search.
        wanted = named or ([] if shown or not turn.searches else list(turn.searches[-1]))
        for slug in [s for s in wanted if s not in shown][:max(MAX_SHOWN - len(shown), 0)]:
            try:
                turn.outbox.append(await template_picture(server, slug))
            except Exception:   # a picture is never worth losing the reply for
                log.exception("Could not get the picture of %s", slug)
        # As in the reply, so that "the second one" means the same to the user and to the model.
        turn.outbox.sort(key=lambda p: named.index(p.slug) if p.slug in named else len(named))
        turn.outbox = turn.outbox[:MAX_SHOWN]
        if turn.outbox and not turn.searches:
            turn.searches.append(found)
        return reply

    @agent.tool
    async def show_memes(ctx: RunContext[Turn], slugs: list[str]) -> str:
        """Send the user the pictures of these templates, with their names.

        Args:
            slugs: At most 3 templates returned by search_memes, best first.
        """
        ctx.deps.stage = "search"
        pictures = [await template_picture(server, slug) for slug in slugs[:MAX_SHOWN]]
        ctx.deps.outbox.extend(pictures)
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
    shown = [p.slug for p in turn.outbox if p.slug]
    actions = turn.actions + ([f"the user saw these templates, in this order: {', '.join(shown)}"] if shown else [])
    if actions:
        prompt.append(f"(What you did for this request: {'; '.join(actions)})")
    return result.output, [ModelRequest(parts=[UserPromptPart(prompt)]),
                           ModelResponse(parts=[TextPart(result.output)])]
