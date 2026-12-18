# Letting Claude turn Waves plugin knobs

The Logic tool server can't change third-party plugin settings. Instead, the ears server opens a **virtual MIDI controller** called **Logic Mix Agent**. You link each knob to it once with Logic's **Learn**, and after that Claude can turn it. This works for any plugin: Waves, stock or otherwise.

Start small: link 2–4 knobs on the buses you care about most, such as the speech, leads and BGVs. You can add more later.

## 1. Make your strip map

```bash
cd ~/logic-mix-agent
cp strip_map.example.yaml strip_map.yaml
```

Open `strip_map.yaml`. Each entry says which track, which plugin and parameter, the MIDI channel and CC, and the range. The example is already set up for your **-SPEECH BUSS-** chain (F6, RDeEsser, Renaissance Compressor), plus **-LEADS BUSS-**, **-BGV BUSS-** and **-DRUMZ BUSS-**. Edit it to match your plugins:

- Track names must match Logic exactly (Claude forgives case and dashes).
- Each track gets its own **channel** (1–16). Inside a track, each control needs its own **cc**.
- `min`/`max` must be the range of the parameter as the plugin shows it.

## 2. Set up the plugins so one knob does one job

Dynamic EQs work best. For example, in **F6** on -SPEECH BUSS-:

- **Band 3**: ~3.5 kHz, Q ~1.5, dynamic, threshold low. Then **Range** becomes the "harsh cut" knob.
- **Band 2**: ~300 Hz, Q ~1. Then **Gain** becomes the "mud cut" knob.

Save the result as a channel strip setting so you can reuse it in every service project.

## 3. Link each knob with Learn

1. Start Claude Code (`claude`) in Terminal. The MIDI controller only exists while it's running.
2. Ask: *"Open the plugin MIDI port: run list_controls, then learn_control for -SPEECH BUSS- harsh_cut, but wait for my go."*
3. In Logic, open the **F6** window on -SPEECH BUSS- and **click the Band 3 Range knob**.
4. Press **⌘L** (Logic Pro → Control Surfaces → **Learn Assignment for "…Range"**).
5. Tell Claude: *"go"*. It wiggles the controller, Logic catches it, and the knob parks at its default.
6. Press **⌘L** again to leave Learn mode.
7. Check: *"Set -SPEECH BUSS- harsh_cut to -6"*. The knob in F6 should move to about −6.

Repeat for each control. If a Waves knob doesn't respond to the click, switch that plugin window to Logic's generic **Controls** view (the View menu in the plugin header) and click the parameter there.

> Logic stores these links in its own settings. If you reorder or rename the buses, or move a plugin to another slot, re-learn the affected knobs.

## 4. Check the scale once

After the first move, compare the value Claude reports with the number on the plugin. If they're off, adjust that control's `min`/`max` in `strip_map.yaml`. Claude maps values in a straight line between them.

## Using it

- *"The preacher sounds harsh, fix it."* Claude listens, finds the harsh frequency, and turns harsh_cut down in small steps, listening after each one.
- *"Too much de-essing on the leads."* Claude raises the deess threshold.
- *"Undo that."* Claude knows the last value it sent and puts it back.

MIDI only goes one way, so Claude can't read the knob. It remembers what it last sent. If you change a knob by hand, tell Claude, or ask it to `sync_controls` to push its remembered values back.
