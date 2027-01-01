"""A stand-in for the Il Mematore server, with the same tools. It writes down what it receives."""
import io
import json
import os
import sys

from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image as Picture

mcp = MCPServer("il-mematore", instructions="Instructions of the fake server.")

TEMPLATES = {"drake": "Drake", "doge": "Doge", "buff-doge-vs-cheems": "Buff Doge vs. Cheems",
             "who-would-win": "Who Would Win?", "two-buttons": "Two Buttons"}


def _jpeg(color):
    out = io.BytesIO()
    Picture.new("RGB", (40, 30), color).save(out, "JPEG")
    return Image(data=out.getvalue(), format="jpeg")


def _log(tool, arguments):
    with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": tool, "arguments": arguments}) + "\n")


@mcp.tool()
def search_memes(query: str, english: str, language: str, n: int = 10) -> list[dict]:
    _log("search_memes", {"query": query})
    return [{"slug": slug, "name": name, "layouts": {"boxes": ["no", "yes"]}} for slug, name in TEMPLATES.items()]


@mcp.tool(structured_output=False)
def get_template(slug: str) -> list:
    _log("get_template", {"slug": slug})
    if slug not in TEMPLATES:
        raise ToolError(f"There is no template '{slug}'.")
    return [{"slug": slug, "name": TEMPLATES[slug]}, _jpeg("orange")]


@mcp.tool(structured_output=False)
def render_meme(slug: str, layout: str | None = None, texts: list[str] = [], images: list[str] = [],
                extra_picture: str = "", position: str = "right", caption: str = "",
                attachments: list[dict] = []) -> list:
    _log("render_meme", {"slug": slug, "texts": texts, "images": images, "extra_picture": extra_picture,
                         "attachments": attachments})
    return [_jpeg("blue")]


@mcp.tool()
def new_upload_link() -> str:
    return "link"


if __name__ == "__main__":
    # The same options as the real server.
    mcp.run(transport="streamable-http", host="127.0.0.1", port=int(sys.argv[1]), stateless_http=True,
            json_response=True)
