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

Other logic-mix-ears tools: `check_masking` (two captures), `compare_to_reference`,
`analyse_bounce`, `fader_to_db` / `db_to_fader` / `calibrate_fader`, plugin
controls (`list_controls`, `set_control`, `nudge_control`, `learn_control`,
`sync_controls`), `read_brief`, `list_audio_inputs`.

If a capture comes back silent, Logic's output is probably not set to the
Multi-Output Device that includes BlackHole 2ch — tell the user (docs/LIVE_LISTENING.md).
