"""MCP server for Claude Code / the Claude desktop app: ears, plugin hands, briefs.

Pair it with the Logic Pro MCP server. Claude runs on your Claude subscription.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import analysis, ax, capture, controls, faders
from .brief import brief_to_prompt, load_brief
from .prompts import SYSTEM_PROMPT

server = MCPServer(name="logic-mix-ears", version="0.4.0", instructions=SYSTEM_PROMPT)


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


# ---------------------------------------------------------------- plugins (no linking)
# Accessibility-based: works on any plugin, Waves included, via Logic's Controls view.

@server.tool(description=(
    "List Logic's open windows (index, title, header menu). Plugin windows show the "
    "track name as title and the plugin in header_menu."
))
@readable_errors
def plugin_windows() -> str:
    return _j(ax.list_windows())


@server.tool(description=(
    "Open a plugin's window from the Mixer, e.g. track='-LEADS BUSS-', plugin='RDeEsser'. "
    "The Mixer must be open and that strip visible. Best effort; if it fails use "
    "ui_find/ui_press or ask the user to double-click the slot."
))
@readable_errors
def open_plugin(track: str, plugin: str) -> str:
    return _j(ax.open_plugin(track, plugin))


@server.tool(description=(
    "Switch a plugin window to Logic's generic Controls view (plain named sliders). "
    "Needed before reading or setting Waves and other custom-GUI plugins. "
    "window = title text (e.g. track name) or index from plugin_windows."
))
@readable_errors
def plugin_controls_view(window: str) -> str:
    return _j(ax.controls_view(window))


@server.tool(description=(
    "Read every parameter in a plugin window (Controls view): name, current value, "
    "range and the value text Logic displays. Optional name_filter, e.g. 'band 3'."
))
@readable_errors
def plugin_controls(window: str, name_filter: str = "") -> str:
    return _j(ax.plugin_controls(window, name_filter))


@server.tool(description=(
    "Set a plugin parameter by name to a value in the units Logic displays, e.g. "
    "control='Threshold', value='-30 dB'; 'Freq' '8 kHz'; 'FilterType' 'BandPass'. "
    "It searches the slider until the display matches, then returns before/after "
    "display text. Read plugin_controls first."
))
@readable_errors
def plugin_set(window: str, control: str, value: str) -> str:
    return _j(ax.set_value(window, control, value))


@server.tool(description=(
    "Move a numeric plugin parameter up/down by delta in its displayed units, e.g. "
    "control='Threshold', delta=-4 (4 dB lower). Returns before/after."
))
@readable_errors
def plugin_nudge(window: str, control: str, delta: float) -> str:
    return _j(ax.nudge(window, control, delta))


@server.tool(description="List a plugin window's presets (factory and user) and the current one.")
@readable_errors
def plugin_presets(window: str) -> str:
    return _j(ax.presets(window))


@server.tool(description=(
    "Load a plugin preset by name (partial match ok), e.g. 'Hi Hat Leakage Reducer'. "
    "A good starting point before fine-tuning with plugin_set. Read plugin_controls "
    "before and after so the change log shows what the preset changed."
))
@readable_errors
def plugin_load_preset(window: str, name: str) -> str:
    return _j(ax.load_preset(window, name))


@server.tool(description=(
    "Low-level: find UI elements in Logic whose text contains `text` (optionally in one "
    "window, optionally limited to roles like AXButton). Returns paths for ui_press."
))
@readable_errors
def ui_find(text: str, window: str = "", roles: str = "") -> str:
    return _j(ax.find(text, window or None, [r.strip() for r in roles.split(",") if r.strip()] or None))


@server.tool(description=(
    "Logic transport without keyboard focus: action = play, stop, cycle (toggle), "
    "go_to_start, rewind, forward, record. Presses Logic's control-bar buttons via "
    "Accessibility, so it works even when Chrome or Terminal is in front. Prefer this "
    "over the logic-pro transport tools. With Cycle on, play starts at the cycle start: "
    "the reliable way to replay the same bars for before/after listening."
))
@readable_errors
def transport(action: str) -> str:
    return _j(ax.transport(action))


@server.tool(description=(
    "Open the menu of a UI element (path from ui_find/ui_dump) and choose through "
    "submenus, items given as a list, e.g. path of Lead Vox 1's first empty insert slot "
    "and items ['Dynamics', 'Noise Gate', 'Mono'] to insert a plugin, or ['Audio Units', "
    "'Waves', 'C1 gate Mono']. On a miss it lists the items available at that step."
))
@readable_errors
def ui_menu(path: str, items: list[str]) -> str:
    return _j(ax.menu_select(path, items))


@server.tool(description=(
    "List the Mixer strips currently in view: name, number of plug-ins, empty slots."
))
@readable_errors
def mixer_strips() -> str:
    return _j(ax.mixer_strips())


@server.tool(description=(
    "Open every plug-in on a Mixer strip by track name (e.g. 'MASTER/LIMIT BUSS', "
    "'MIX BUSS', '-BASS BUSS-'). Scrolls the Mixer to find off-screen strips. Returns "
    "the opened windows as 'track / plugin' for plugin_controls / plugin_set. Set "
    "open_windows=false to only count the slots."
))
@readable_errors
def strip_plugins(track: str, open_windows: bool = True) -> str:
    return _j(ax.strip_plugins(track, open_windows))


@server.tool(description=(
    "Insert a plug-in on a Mixer strip, in the first empty slot after its existing "
    "plug-ins, choosing through the plug-in menu: e.g. track='Lead Vox 1', items="
    "['Dynamics', 'Noise Gate', 'Mono'] or ['Audio Units', 'Waves', 'C1 gate Mono']. "
    "On a miss, the error lists the menu items available at that step."
))
@readable_errors
def insert_plugin(track: str, items: list[str]) -> str:
    return _j(ax.insert_plugin(track, items))


@server.tool(description=(
    "Select a track by name (e.g. 'MASTER/LIMIT BUSS', 'MIX BUSS', 'Lead Vox 1') without "
    "Logic being in front. The left inspector then shows that track's channel strip with "
    "its insert slots: then use ui_strip on the main window to find and open its plugins. "
    "This is the way to reach output/master/bus plugins when the Mixer won't show them."
))
@readable_errors
def select_track(name: str) -> str:
    return _j(ax.select_track(name))


@server.tool(description=(
    "Search a whole window (e.g. the main Tracks window with the Mixer) for text like a "
    "track name ('MASTER/LIMIT BUSS') and show the surrounding channel strip with its "
    "insert slots, paths and available actions. Use this to find plugin slots to open "
    "(ui_press) or empty slots to insert into (ui_menu)."
))
@readable_errors
def ui_strip(window: str, text: str) -> str:
    return "\n".join(ax.strip_context(window, text))


@server.tool(description="Low-level: press a UI element by path (from ui_find/ui_dump).")
@readable_errors
def ui_press(path: str) -> str:
    return _j(ax.press(path))


@server.tool(description=(
    "Low-level: dump a window's UI tree (paths, roles, titles, values) to understand an "
    "unfamiliar layout. Use text_filter to narrow it."
))
@readable_errors
def ui_dump(window: str, max_depth: int = 8, text_filter: str = "") -> str:
    return "\n".join(ax.dump(window, max_depth=max_depth, text_filter=text_filter))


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
