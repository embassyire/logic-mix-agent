# Plugin control without linking

Claude can read and change **any plugin's settings**, Waves included, with no ⌘L linking. It uses Logic's built-in **Controls view**, the plain list of named sliders every plugin has, and macOS Accessibility, the same permission Terminal already has.

## What Claude does

1. **Opens the plugin**, e.g. RDeEsser on -LEADS BUSS-, from the Mixer (or you double-click the slot).
2. **Switches the window to Controls view.** Waves' own graphics can't be read, but the Controls view can.
3. **Reads every parameter** with its current value: *Threshold −20.0 dB, Frequency 6.0 kHz…*
4. **Sets the one it needs by name**, then reads it back to confirm.
5. Listens again to check the result.

You can switch any plugin back to its normal look with the **View** menu at the top of its window (Editor).

## Try it

Have Logic on the same desktop as Terminal, with the Mixer open, then in Claude Code:

> *"Open RDeEsser on -LEADS BUSS-, switch it to Controls view and list its settings."*

> *"Lower the RDeEsser threshold on -LEADS BUSS- by 4 dB."*

## If something doesn't work

This is new, and Logic's window layout can differ from what I expected. If Claude can't find a window or control, run this in Terminal with the plugin window open and paste the output to me (or let Claude Code read it):

```bash
logic-mix-ax windows
logic-mix-ax view "-LEADS BUSS-"
logic-mix-ax controls "-LEADS BUSS-"
logic-mix-ax dump "-LEADS BUSS-" | head -80
```

## Good to know

- Keep **Logic on the same desktop** as Terminal, and close dialogs (including the Controller Assignments window).
- Plugin windows open and close while Claude works. That's normal.
- **Never during a live stream.** Use it in rehearsal or a virtual soundcheck, then save the channel strip settings.
- The older MIDI linking (docs/WAVES_CONTROL.md) still works as a fallback for any knob that refuses.
