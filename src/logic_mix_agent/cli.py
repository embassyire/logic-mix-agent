"""Command line entry point: `logic-mix`."""

from __future__ import annotations

import argparse
import asyncio
import sys

from claude_agent_sdk import ClaudeSDKClient
from dotenv import load_dotenv

from .agent import build_options, render
from .brief import brief_to_prompt, load_brief


async def run(first_prompt: str | None, interactive: bool) -> None:
    async with ClaudeSDKClient(options=build_options()) as client:
        prompt = first_prompt
        while True:
            if prompt is None:
                try:
                    prompt = input("\nmix> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return
                if prompt.lower() in {"exit", "quit", "q"}:
                    return
                if not prompt:
                    prompt = None
                    continue
            await client.query(prompt)
            async for message in client.receive_response():
                render(message)
            if not interactive:
                return
            prompt = None


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="AI mixing assistant for Logic Pro")
    parser.add_argument("instruction", nargs="?", help="What you want done to the mix")
    parser.add_argument("-b", "--brief", help="Path to a YAML mix brief")
    parser.add_argument("-i", "--interactive", action="store_true", help="Keep the session open for more notes")
    args = parser.parse_args()

    parts = []
    if args.brief:
        parts.append(brief_to_prompt(load_brief(args.brief)))
    if args.instruction:
        parts.append(args.instruction)
    first = "\n\n".join(parts) or None

    if first is None and not args.interactive:
        parser.print_help()
        sys.exit(1)

    asyncio.run(run(first, args.interactive or first is None))


if __name__ == "__main__":
    main()
