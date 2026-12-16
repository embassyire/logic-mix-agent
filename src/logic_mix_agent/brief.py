"""Load a YAML mix brief and turn it into instructions for the agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_brief(path: str | Path) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Brief {path} must be a YAML mapping")
    return data


def brief_to_prompt(brief: dict[str, Any]) -> str:
    lines = ["Mix this session according to the following brief."]
    for key in ("song", "genre", "reference"):
        if brief.get(key):
            lines.append(f"{key.capitalize()}: {brief[key]}")
    if brief.get("overall"):
        lines.append(f"\nOverall direction:\n{str(brief['overall']).strip()}")
    tracks = brief.get("tracks") or {}
    if tracks:
        lines.append("\nPer-track notes:")
        lines += [f"- {name}: {note}" for name, note in tracks.items()]
    dnt = brief.get("do_not_touch") or []
    if dnt:
        lines.append("\nDo not touch:")
        lines += [f"- {item}" for item in dnt]
    targets = brief.get("targets") or {}
    if targets:
        lines.append("\nTargets for the bounced mix:")
        lines += [f"- {k}: {v}" for k, v in targets.items()]
    return "\n".join(lines)
