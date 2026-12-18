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
1. For play/stop use the logic-mix-ears `transport` tool (play, stop, cycle,
   go_to_start). It presses Logic's own buttons via Accessibility, so it works even
   when Chrome or Terminal is in front. The logic-pro transport tools send
   keystrokes and fail unless Logic is frontmost.
2. For before/after comparisons, use a cycle: with Cycle on, play always starts at
   the cycle start, so both captures cover the same bars. If no cycle is set, ask
   the user to set one over the bars to compare.
3. `transport play`, immediately `listen` (seconds + short label), then
   `transport stop`. Report the measurements in plain language.

If you can't start playback, tell the user "Press play in Logic, I'm listening
now" and call `listen` with `wait_for_play_seconds: 60`.

## Reaching plugins on any channel (incl. MIX BUSS / MASTER)

- `strip_plugins(track)` opens every plug-in on that Mixer strip, scrolling the
  Mixer to off-screen strips (outputs, master) automatically, and returns the
  windows as "track / plugin". The Mixer must be open (X).
- `insert_plugin(track, items)` adds a plug-in in the first empty slot after the
  existing ones, e.g. items ['Dynamics', 'Noise Gate', 'Mono'] or ['Audio Units',
  'Waves', 'C1 gate Mono']. On a miss the error lists the menu items there.
- `mixer_strips` lists the strips in view. Low-level fallbacks: `ui_strip`,
  `ui_menu`, `ui_press`.
Changes to MASTER/LIMIT BUSS affect everything incl. livestream loudness: say so
and confirm with the user before changing the master.

## Changing plugin settings (any plugin, no linking)

Use the Accessibility plugin tools from logic-mix-ears — they work on Waves and
every other plugin without MIDI linking:
1. `plugin_windows` to see what's open. Plugin windows are titled with the track
   name; when one track has several plugin windows open, address a window as
   "track / plugin", e.g. "-LEADS BUSS- / F6". If the plugin isn't open, `open_plugin`
   (track + plugin name). Best: `strip_plugins(track)` opens all of a strip's
   plug-ins. Last resort: ask the user to click the slot.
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
