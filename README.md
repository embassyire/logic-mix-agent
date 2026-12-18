# logic-mix-agent

An AI mixing assistant that works **inside your Logic Pro project**. You chat with Claude in plain English and it sets faders, pans, sends and plugins in your session. Everything stays editable in Logic.

**No API key needed.** It runs through the Claude desktop app or Claude Code on your normal Claude subscription.

```
 you ──► Claude desktop app / Claude Code  (your subscription)
              │
              ├──► Logic Pro MCP server ──► Logic Pro      (the hands)
              └──► logic-mix-ears (this repo)              (the ears + briefs)
```

- **Hands:** [MongLong0214/logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp) drives Logic: faders, pans, mutes, solos, sends and transport.
- **Ears (this repo):**
  - `listen` records what Logic is playing, live through BlackHole, and measures it. It reports loudness, loudness range, peak, balance and width, plus **harshness** events with timestamps and the worst frequency, **sibilance** bursts, and **speech clarity**.
  - `check_masking` finds where two sources fight. `compare_to_reference` compares the mix with a track you like. `analyse_bounce` does the same measurements on a file.
  - `fader_to_db` / `db_to_fader` convert Logic's raw fader positions to dB and back.
- **Plugin hands (this repo):** Claude reads and sets **any plugin's parameters by name**, Waves included, through Logic's Controls view and macOS Accessibility. No linking is needed ([docs/PLUGIN_CONTROL.md](docs/PLUGIN_CONTROL.md)). Linking knobs over MIDI with Logic's Learn remains as a fallback.
- **Rules:** the ears server gives Claude its mix-engineer working rules automatically: listen, act, listen again; small moves; check automation; never delete; respect do-not-touch; end with a change log.

## Setup (macOS, Apple silicon)

### 1. Logic Pro MCP server
```bash
brew tap MongLong0214/logic-pro-mcp https://github.com/MongLong0214/logic-pro-mcp
brew install logic-pro-mcp
LogicProMCP --check-permissions
which LogicProMCP        # note this path
```
In System Settings → Privacy & Security, allow **Accessibility** and **Automation** for the Claude app (and Terminal, if you use Claude Code). Follow that repo's README for the control-surface setup in Logic.

### 2. This project
```bash
brew install python@3.12
git clone https://github.com/embassyire/logic-mix-agent.git ~/logic-mix-agent
cd ~/logic-mix-agent
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                   # all tests should pass
```

### 3a. Connect to the Claude desktop app
Claude → Settings → Developer → **Edit Config**. That opens `claude_desktop_config.json`. Copy in the contents of [`claude_desktop_config.example.json`](claude_desktop_config.example.json), replacing `YOUR_USERNAME` and the LogicProMCP path with yours. Fully quit and reopen Claude. The tools should appear under the tools (🔨) icon.

### 3b. Or connect to Claude Code
```bash
cd ~/logic-mix-agent
claude mcp add logic -- "$(which LogicProMCP)"
claude mcp add logic-mix-ears -- ~/logic-mix-agent/.venv/bin/logic-mix-ears
claude
```

### 4. Optional setups (do these when you're ready)
- **Live listening:** [docs/LIVE_LISTENING.md](docs/LIVE_LISTENING.md) (BlackHole + Multi-Output Device, about 10 min)
- **Plugin control:** [docs/PLUGIN_CONTROL.md](docs/PLUGIN_CONTROL.md) (nothing to set up; just try it)
- **MIDI-linked knobs (fallback):** [docs/WAVES_CONTROL.md](docs/WAVES_CONTROL.md)

### Updating
```bash
cd ~/logic-mix-agent && git pull && source .venv/bin/activate && pip install -e ".[dev]"
```
Then restart Claude Code.

## Using it

Open a **copy** of your session in Logic with the Mixer window showing, then chat:

- *"List my tracks and their fader and pan settings. Don't change anything."* (do this first, as a connection test)
- *"Turn the lead vocal up 1 dB."*
- *"Read my brief at ~/logic-mix-agent/briefs/example.yaml and mix to it."*
- *"I bounced it to ~/Music/Bounces/song_v1.wav. Check it against the brief's targets."*
- *"Play the second chorus and listen. The BGVs sound harsh. Fix it and check again."* (live listening)
- *"Are the keys masking the preacher? Check by soloing each."* (live listening)
- *"The preacher is too edgy. Turn harsh_cut down a bit."* (Waves control)

## Optional: standalone CLI (API key, pay per use)

For scripting or running unattended there is also a `logic-mix` command built on the Claude Agent SDK. It needs an `ANTHROPIC_API_KEY`:
```bash
pip install -e ".[api]"
cp .env.example .env     # add key
logic-mix -i
```

## Roadmap

- [x] Plain-language mixing moves in a live Logic session
- [x] YAML mix briefs
- [x] Live listening (BlackHole capture)
- [x] Smarter ears: harshness, sibilance, speech clarity, loudness range, masking, reference matching
- [x] Waves / any plugin control by parameter name, no linking (Accessibility)
- [x] MIDI Learn fallback with strip map
- [x] Fader position to dB conversion (calibratable)
- [ ] Snapshots and undo of the whole mixer state
- [ ] Profile for recurring service sessions ("prep this week's service")
- [ ] Small app UI on top

## Known limits

Logic has no official API. The Logic tool server can't write third-party plugin parameters (this repo does it through Logic's Controls view, which is new and may need tuning on your Mac), can't open track stacks in Logic 13.0.1 (Option-click a stack triangle yourself), and reports faders as raw positions (converted with the calibration). Plugin controls are one-way, so Claude remembers what it sent but can't read the knob back. Moves can fail if Logic's windows are on another desktop or in an unexpected state. Keep Logic in front and the Mixer open while Claude works.
