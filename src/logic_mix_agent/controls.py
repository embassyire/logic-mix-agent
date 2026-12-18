"""Plugin control for Waves (or any plugin) through a virtual MIDI controller.

The Logic tool server cannot write third-party plugin parameters. Instead this
module opens a virtual MIDI port ("Logic Mix Agent"). You link each plugin knob
to a MIDI CC once with Logic's Learn (docs/WAVES_CONTROL.md), and the strip map
(strip_map.yaml) tells Claude which knob is which, its range and its unit.

MIDI is one-way: Logic does not report the knob back. We therefore remember the
last value we sent. Use `sync` to push known values after a fresh session.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import yaml

STATE_DIR = Path(os.getenv("LOGIC_MIX_STATE_DIR", "~/.logic-mix-agent")).expanduser()
DEFAULT_MAP = os.getenv("LOGIC_MIX_STRIP_MAP", "~/logic-mix-agent/strip_map.yaml")


class ControlError(RuntimeError):
    pass


# ---------------------------------------------------------------- strip map

def load_map(path: str | None = None) -> dict[str, Any]:
    p = Path(path or DEFAULT_MAP).expanduser()
    if not p.exists():
        raise ControlError(
            f"No strip map at {p}. Copy strip_map.example.yaml to that path (or set "
            "LOGIC_MIX_STRIP_MAP) and fill it in for your session."
        )
    data = yaml.safe_load(p.read_text()) or {}
    tracks = data.get("tracks") or {}
    seen: dict[tuple[int, int], str] = {}
    for tname, t in tracks.items():
        ch = int(t.get("channel", 1))
        if not 1 <= ch <= 16:
            raise ControlError(f"{tname}: MIDI channel must be 1-16")
        for cname, c in (t.get("controls") or {}).items():
            cc = int(c["cc"])
            if not 0 <= cc <= 127:
                raise ControlError(f"{tname}/{cname}: cc must be 0-127")
            if float(c["min"]) == float(c["max"]):
                raise ControlError(f"{tname}/{cname}: min and max must differ")
            key = (ch, cc)
            if key in seen:
                raise ControlError(f"{tname}/{cname} reuses channel {ch} CC {cc} already used by {seen[key]}")
            seen[key] = f"{tname}/{cname}"
    data["tracks"] = tracks
    return data


def _lookup(smap, track: str, control: str):
    tracks = smap["tracks"]
    t = tracks.get(track)
    if t is None:  # forgiving match: case-insensitive, ignore dashes/spaces
        norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
        matches = [k for k in tracks if norm(k) == norm(track)]
        if len(matches) != 1:
            raise ControlError(f"Track '{track}' is not in the strip map. Mapped tracks: {list(tracks)}")
        track, t = matches[0], tracks[matches[0]]
    c = (t.get("controls") or {}).get(control)
    if c is None:
        raise ControlError(f"'{control}' is not mapped on {track}. Mapped: {list(t.get('controls') or {})}")
    return track, int(t.get("channel", 1)), c


def value_to_cc(value: float, c: dict) -> int:
    lo, hi = float(c["min"]), float(c["max"])
    frac = (float(value) - lo) / (hi - lo)
    return int(round(min(max(frac, 0.0), 1.0) * 127))


def cc_to_value(cc: int, c: dict) -> float:
    lo, hi = float(c["min"]), float(c["max"])
    return round(lo + (cc / 127) * (hi - lo), 2)


# ---------------------------------------------------------------- state

def _state_path() -> Path:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return STATE_DIR / "control_state.json"


def load_state() -> dict[str, Any]:
    p = _state_path()
    return json.loads(p.read_text()) if p.exists() else {}


def _save_state(state):
    _state_path().write_text(json.dumps(state, indent=2))


def _log(entry):
    with (STATE_DIR / "control_log.jsonl").open("a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **entry}) + "\n")


# ---------------------------------------------------------------- MIDI

class MidiOut:
    """Lazily opened virtual MIDI port. Tests swap in a fake via `set_backend`."""

    _port = None
    _factory = None

    @classmethod
    def set_backend(cls, factory):
        cls._port, cls._factory = None, factory

    @classmethod
    def port(cls, name: str):
        if cls._port is None:
            if cls._factory:
                cls._port = cls._factory(name)
            else:
                try:
                    import mido
                    cls._port = mido.open_output(name, virtual=True)
                except Exception as e:  # rtmidi missing, no CoreMIDI, etc.
                    raise ControlError(f"Could not open virtual MIDI port '{name}': {e}") from e
        return cls._port

    @classmethod
    def cc(cls, name: str, channel: int, cc: int, value: int):
        import mido
        cls.port(name).send(mido.Message("control_change", channel=channel - 1, control=cc, value=value))


def _port_name(smap):
    return smap.get("midi_port", "Logic Mix Agent")


# ---------------------------------------------------------------- actions

def list_controls(path: str | None = None) -> dict[str, Any]:
    smap = load_map(path)
    state = load_state()
    out = {}
    for tname, t in smap["tracks"].items():
        out[tname] = {}
        for cname, c in (t.get("controls") or {}).items():
            key = f"{tname}/{cname}"
            out[tname][cname] = {
                "plugin": c.get("plugin"), "param": c.get("param"),
                "range": [c["min"], c["max"]], "unit": c.get("unit", ""),
                "last_sent": state.get(key, {}).get("value"),
                "description": c.get("description", ""),
            }
    return {"midi_port": _port_name(smap), "tracks": out,
            "note": "last_sent is what we last sent; it is unknown (null) until set or synced."}


def set_control(track: str, control: str, value: float, path: str | None = None) -> dict[str, Any]:
    smap = load_map(path)
    tname, ch, c = _lookup(smap, track, control)
    lo, hi = sorted([float(c["min"]), float(c["max"])])
    clamped = min(max(float(value), lo), hi)
    cc_val = value_to_cc(clamped, c)
    MidiOut.cc(_port_name(smap), ch, int(c["cc"]), cc_val)
    key = f"{tname}/{control}"
    state = load_state()
    old = state.get(key, {}).get("value")
    state[key] = {"value": cc_to_value(cc_val, c), "cc_value": cc_val}
    _save_state(state)
    _log({"track": tname, "control": control, "old": old, "new": state[key]["value"]})
    return {
        "track": tname, "control": control, "plugin": c.get("plugin"), "param": c.get("param"),
        "old": old, "new": state[key]["value"], "unit": c.get("unit", ""),
        "requested": value, "clamped": clamped != float(value),
        "midi": {"channel": ch, "cc": int(c["cc"]), "value": cc_val},
    }


def nudge_control(track: str, control: str, delta: float, path: str | None = None) -> dict[str, Any]:
    smap = load_map(path)
    tname, _, c = _lookup(smap, track, control)
    cur = load_state().get(f"{tname}/{control}", {}).get("value")
    if cur is None:
        cur = c.get("default")
        if cur is None:
            raise ControlError(
                f"Current value of {tname}/{control} is unknown. Set it once with set_control "
                "(or add a 'default' to the strip map) before nudging."
            )
    return set_control(tname, control, float(cur) + float(delta), path)


def learn_control(track: str, control: str, path: str | None = None, seconds: float = 30) -> dict[str, Any]:
    """Keep wiggling the CC for `seconds` so the user has time to click the knob in
    Logic and press Cmd-L; Logic's Learn catches it. Then park it at its default."""
    smap = load_map(path)
    tname, ch, c = _lookup(smap, track, control)
    name, cc = _port_name(smap), int(c["cc"])
    sweep = list(range(0, 128, 8)) + list(range(127, -1, -8))
    end = time.monotonic() + max(1.0, min(float(seconds), 120.0))
    sent = 0
    while True:
        for v in sweep:
            MidiOut.cc(name, ch, cc, v)
            sent += 1
            time.sleep(0.03)
        if time.monotonic() >= end:
            break
    park = c.get("default")
    result = {"track": tname, "control": control, "midi": {"channel": ch, "cc": cc}, "messages_sent": sent}
    if park is not None:
        result["parked_at"] = set_control(tname, control, park, path)["new"]
    return result


def sync_controls(path: str | None = None) -> dict[str, Any]:
    """Re-send every remembered value (or default) so Logic matches our state."""
    smap = load_map(path)
    state = load_state()
    sent = []
    for tname, t in smap["tracks"].items():
        for cname, c in (t.get("controls") or {}).items():
            v = state.get(f"{tname}/{cname}", {}).get("value", c.get("default"))
            if v is not None:
                set_control(tname, cname, v, path)
                sent.append(f"{tname}/{cname}={v}")
    return {"sent": sent}
