"""Convert Logic's raw 0-1 fader positions (what the Logic tool server reports)
to dB and back, by interpolating between known calibration points.

Seed points were read off a real session (connector value vs Logic's display).
Add your own with `add_point` to make it more exact, especially below -10 dB.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

STATE_DIR = Path(os.getenv("LOGIC_MIX_STATE_DIR", "~/.logic-mix-agent")).expanduser()

SEED_POINTS = [  # (position, dB)
    (0.567, -7.0),
    (0.639, -4.5),
    (0.700, -2.2),
    (0.758, 0.0),  # Logic's default fader position
    (1.000, 6.0),  # Logic's fader maximum
]


def _path() -> Path:
    return STATE_DIR / "fader_calibration.json"


def points() -> list[tuple[float, float]]:
    pts = dict(SEED_POINTS)
    if _path().exists():
        pts.update({float(p): float(d) for p, d in json.loads(_path().read_text())})
    return sorted(pts.items())


def add_point(position: float, db: float) -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    user = json.loads(_path().read_text()) if _path().exists() else []
    user = [p for p in user if abs(p[0] - position) > 1e-4] + [[position, db]]
    _path().write_text(json.dumps(user))
    return {"added": [position, db], "points": len(points())}


def _confidence(x: float, xs: list[float]) -> str:
    if x < xs[0] or x > xs[-1]:
        return "low (extrapolated)"
    gap = min(abs(x - v) for v in xs)
    return "high" if gap < 0.02 else "medium"


def position_to_db(position: float) -> dict:
    pts = points()
    xs, ys = [p for p, _ in pts], [d for _, d in pts]
    if position <= 0:
        return {"position": position, "db": "-inf", "confidence": "high"}
    if position < xs[0]:  # extrapolate with the slope of the lowest segment
        slope = (ys[1] - ys[0]) / (xs[1] - xs[0])
        db = ys[0] + slope * (position - xs[0])
    else:
        db = float(np.interp(position, xs, ys))
    return {"position": position, "db": round(db, 1), "confidence": _confidence(position, xs)}


def db_to_position(db: float) -> dict:
    pts = points()
    xs, ys = [p for p, _ in pts], [d for _, d in pts]
    if db < ys[0]:
        slope = (xs[1] - xs[0]) / (ys[1] - ys[0])
        pos = xs[0] + slope * (db - ys[0])
    else:
        pos = float(np.interp(db, ys, xs))
    pos = min(max(pos, 0.0), 1.0)
    return {"db": db, "position": round(pos, 3), "confidence": _confidence(pos, xs)}
