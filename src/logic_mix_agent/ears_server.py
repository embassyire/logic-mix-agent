"""MCP server for the Claude desktop app / Claude Code: the agent's ears and briefs.

Pair it with a Logic Pro MCP server (the hands). Claude, running on your normal
Claude subscription, does the thinking, so no API key is needed.
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from .analysis import analyse_file
from .brief import brief_to_prompt, load_brief
from .prompts import SYSTEM_PROMPT

server = MCPServer(
    name="logic-mix-ears",
    version="0.2.0",
    instructions=SYSTEM_PROMPT,
)


@server.tool(description=(
    "Measure a bounced mix file (WAV/AIFF): integrated LUFS, sample peak, crest "
    "factor, band balance and stereo width. Pass an absolute path or ~/ path."
))
def analyse_bounce(path: str) -> str:
    return json.dumps(analyse_file(path), indent=2)


@server.tool(description=(
    "Read a YAML mix brief (overall direction, per-track notes, do-not-touch list, "
    "loudness targets) and return it as mixing instructions."
))
def read_brief(path: str) -> str:
    from pathlib import Path

    return brief_to_prompt(load_brief(Path(path).expanduser()))


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
