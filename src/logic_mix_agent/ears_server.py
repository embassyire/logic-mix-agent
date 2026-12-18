"""MCP server for Claude Code / the Claude desktop app: ears, plugin hands, briefs.

Pair it with the Logic Pro MCP server. Claude runs on your Claude subscription.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import analysis, capture, controls, faders
from .brief import brief_to_prompt, load_brief
from .prompts import SYSTEM_PROMPT

server = MCPServer(name="logic-mix-ears", version="0.3.0", instructions=SYSTEM_PROMPT)


def _j(obj) -> str:
    return json.dumps(obj, indent=2, default=str)


def readable_errors(fn):
    """Show Claude the real error message instead of a generic failure."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolError:
            raise
        except Exception as e:
            raise ToolError(f"{type(e).__name__}: {e}") from e
    return wrapper


# ---------------------------------------------------------------- listening

@server.tool(description=(
    "Record what Logic is playing right now (via the BlackHole virtual device) for "
    "`seconds` (1-120) and analyse it: loudness, peak, balance, width, harshness "
    "events with timestamps and worst frequency, sibilance bursts, speech clarity. "
    "Start playback with the Logic tools BEFORE calling this, or set "
    "wait_for_play_seconds (e.g. 60) to wait until the user presses play in Logic "
    "themselves; recording starts the moment audio arrives. Use the waiting mode "
    "whenever the Logic transport tools fail (e.g. Logic not in front). Returns the "
    "saved capture path so it can be reused (e.g. check_masking)."
))
@readable_errors
def listen(seconds: float = 15, label: str = "", device: str = "", wait_for_play_seconds: float = 0) -> str:
    waited = None
    if wait_for_play_seconds > 0:
        waited = capture.wait_for_signal(min(wait_for_play_seconds, 300), device or None)
    path, audio, sr = capture.record(seconds, device or None, label or "capture")
    result = analysis.analyse_signal(audio, sr, str(path))
    if waited is not None:
        result["waited_for_play_s"] = round(waited, 1)
    if result["silent"]:
        result["warning"] = ("Capture is silent. Is Logic playing, and is its output set to the "
                             "Multi-Output Device that includes BlackHole?")
    return _j(result)


@server.tool(description="List audio input devices available for listening.")
@readable_errors
def list_audio_inputs() -> str:
    return _j(capture.list_inputs())


@server.tool(description=(
    "Analyse a bounced mix or capture file (WAV/AIFF): loudness, peak, balance, width, "
    "harshness and sibilance events with timestamps, speech clarity."
))
@readable_errors
def analyse_bounce(path: str) -> str:
    return _j(analysis.analyse_file(path))


@server.tool(description=(
    "Find where two sources fight (masking). Pass two files, e.g. captures of each "
    "track soloed. Returns the clashing frequency bands with severity."
))
@readable_errors
def check_masking(path_a: str, path_b: str) -> str:
    return _j(analysis.compare_masking(path_a, path_b))


@server.tool(description=(
    "Compare a mix (capture or bounce) with a reference track: loudness, dynamics, "
    "width and tonal-balance differences by band."
))
@readable_errors
def compare_to_reference(mix_path: str, reference_path: str) -> str:
    return _j(analysis.compare_to_reference(mix_path, reference_path))


# ---------------------------------------------------------------- faders

@server.tool(description="Convert a raw Logic fader position (0-1) to dB.")
@readable_errors
def fader_to_db(position: float) -> str:
    return _j(faders.position_to_db(position))


@server.tool(description="Convert a dB value to the raw Logic fader position (0-1) to set.")
@readable_errors
def db_to_fader(db: float) -> str:
    return _j(faders.db_to_position(db))


@server.tool(description=(
    "Teach the fader converter a new point: a raw position and the dB value Logic "
    "displays for it. Improves accuracy, especially for low fader settings."
))
@readable_errors
def calibrate_fader(position: float, db: float) -> str:
    return _j(faders.add_point(position, db))


# ---------------------------------------------------------------- plugin controls

@server.tool(description=(
    "List plugin knobs Claude can turn (from the strip map): per track, the plugin, "
    "parameter, range, unit and last value sent."
))
@readable_errors
def list_controls() -> str:
    return _j(controls.list_controls())


@server.tool(description=(
    "Set a mapped plugin knob to a value in its own units (e.g. dB). Example: "
    "track='-SPEECH BUSS-', control='harsh_cut', value=-4."
))
@readable_errors
def set_control(track: str, control: str, value: float) -> str:
    return _j(controls.set_control(track, control, value))


@server.tool(description="Move a mapped plugin knob up or down by `delta` in its own units.")
@readable_errors
def nudge_control(track: str, control: str, delta: float) -> str:
    return _j(controls.nudge_control(track, control, delta))


@server.tool(description=(
    "Setup helper for linking a plugin knob. Keeps wiggling the control's MIDI CC "
    "for `seconds` (default 30) so the user can, during that time, click the knob in "
    "Logic and press Cmd-L; Logic's Learn catches it. Then parks it at its default. "
    "Tell the user BEFORE calling: 'You have 30 seconds: in Logic click the knob, "
    "press Cmd-L, wait 3 seconds, press Cmd-L again, then close the Controller "
    "Assignments window.' Use only when the user is linking knobs."
))
@readable_errors
def learn_control(track: str, control: str, seconds: float = 30) -> str:
    return _j(controls.learn_control(track, control, seconds=seconds))


@server.tool(description="Re-send every remembered plugin value so Logic matches the agent's state.")
@readable_errors
def sync_controls() -> str:
    return _j(controls.sync_controls())


# ---------------------------------------------------------------- briefs

@server.tool(description=(
    "Read a YAML mix brief (overall direction, per-track notes, do-not-touch list, "
    "loudness targets) and return it as mixing instructions."
))
@readable_errors
def read_brief(path: str) -> str:
    return brief_to_prompt(load_brief(Path(path).expanduser()))


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
