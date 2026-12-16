"""Wire Claude to the Logic Pro MCP server and the ears tool."""

from __future__ import annotations

import json
import os
import shlex

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    create_sdk_mcp_server,
    tool,
)

from .analysis import analyse_file
from .prompts import SYSTEM_PROMPT


@tool(
    "analyse_bounce",
    "Measure a bounced mix file (WAV/AIFF): integrated LUFS, sample peak, crest "
    "factor, band balance and stereo width.",
    {"path": str},
)
async def analyse_bounce(args):
    try:
        result = analyse_file(args["path"])
        return {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}
    except Exception as e:  # report back to the agent instead of crashing
        return {"content": [{"type": "text", "text": f"Analysis failed: {e}"}], "is_error": True}


def build_options() -> ClaudeAgentOptions:
    ears = create_sdk_mcp_server("ears", "0.1.0", tools=[analyse_bounce])
    logic = {
        "type": "stdio",
        "command": os.getenv("LOGIC_MCP_COMMAND", "LogicProMCP"),
        "args": shlex.split(os.getenv("LOGIC_MCP_ARGS", "")),
    }
    return ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={"logic": logic, "ears": ears},
        tools=[],  # no shell or file tools: only Logic and the ears
        allowed_tools=["mcp__logic", "mcp__ears"],
        model=os.getenv("LOGIC_MIX_MODEL") or None,
        max_turns=int(os.getenv("LOGIC_MIX_MAX_TURNS", "60")),
    )


def render(message) -> None:
    """Print the agent's progress to the terminal."""
    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, TextBlock):
                print(block.text)
            elif isinstance(block, ToolUseBlock):
                name = block.name.removeprefix("mcp__")
                print(f"  → {name} {json.dumps(block.input)[:120]}")
    elif isinstance(message, ResultMessage) and message.total_cost_usd:
        print(f"\n[done · ${message.total_cost_usd:.3f}]")
