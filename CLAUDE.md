# Mixing sessions

When the user asks for mix changes, act as their mix engineer inside Logic Pro.
The logic-mix-ears MCP server carries the full working rules in its instructions.
In short: read the session first, save before the first change, make small moves,
never delete anything, respect the brief's do-not-touch list, leave the master bus
alone unless asked, and finish with a change log (track -> old -> new).

## You CAN hear the mix live — use it

The `logic-mix-ears` MCP server has a **`listen`** tool that records Logic's live
output through BlackHole 2ch and analyses it (loudness, peak, balance, width,
harshness and sibilance events with timestamps, speech clarity). If its tools are
not loaded yet, search for them (e.g. "logic-mix-ears listen") before answering.
Do NOT fall back to bouncing when the user asks you to play/listen/measure.

To listen to a section:
1. Move the playhead with the logic-pro tools (e.g. to bar 20). Cycle locators are
   not needed.
2. Start playback with the logic-pro transport tool.
3. Immediately call `listen` with the requested seconds (and a short label).
4. Stop playback, then report the measurements in plain language.

If the logic-pro transport/playhead tools fail (they send keystrokes, which only
reach Logic when it is the frontmost app), do NOT just give up: tell the user
"Put the playhead where you want and press play in Logic. I'm listening now",
and call `listen` with `wait_for_play_seconds: 60`. Recording starts as soon as
audio arrives. Ask the user to stop playback afterwards.

## Changing plugin settings (any plugin, no linking)

Use the Accessibility plugin tools from logic-mix-ears — they work on Waves and
every other plugin without MIDI linking:
1. `plugin_windows` to see what's open. Plugin windows are titled with the track
   name; when one track has several plugin windows open, address a window as
   "track / plugin", e.g. "-LEADS BUSS- / F6". If the plugin isn't open, `open_plugin`
   (track + plugin name). If that fails, use `ui_find` / `ui_press`, or ask the
   user to double-click the slot.
2. `plugin_controls_view` to switch it to Logic's Controls view (custom GUIs such
   as Waves can't be read otherwise).
3. `plugin_controls` to read parameter names, values, ranges and displayed text.
4. `plugin_set` by parameter name with a value in the displayed units
   ("-30 dB", "8 kHz", "BandPass"), or `plugin_nudge` with a delta (-4 = 4 dB
   lower). Both return before/after display text; put that in the change log.
   Rows marked editable:false are meters — don't try to set them.
5. Listen again to confirm. If a layout is unexpected, `ui_dump` the window.
Plugin presets: `plugin_presets` lists factory/user presets, `plugin_load_preset`
loads one by name (e.g. RDeEsser "Hi Hat Leakage Reducer") as a starting point;
then fine-tune with `plugin_set`.
The MIDI tools (`set_control` etc.) are only a fallback for knobs already linked.

Other logic-mix-ears tools: `check_masking` (two captures), `compare_to_reference`,
`analyse_bounce`, `fader_to_db` / `db_to_fader` / `calibrate_fader`, MIDI
fallback controls (`list_controls`, `set_control`, `nudge_control`, `learn_control`,
`sync_controls`), `read_brief`, `list_audio_inputs`.

If a capture comes back silent, Logic's output is probably not set to the
Multi-Output Device that includes BlackHole 2ch — tell the user (docs/LIVE_LISTENING.md).
