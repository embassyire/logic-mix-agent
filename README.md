# logic-mix-agent

An AI mixing assistant that works **inside your Logic Pro project**. You chat with Claude in plain English and it sets faders, pans, sends and plugins in your session. Everything stays editable in Logic.

**No API key needed.** It runs through the Claude desktop app or Claude Code on your normal Claude subscription.

```
 you ──► Claude desktop app / Claude Code  (your subscription)
              │
              ├──► Logic Pro MCP server ──► Logic Pro      (the hands)
              └──► logic-mix-ears (this repo)              (the ears + briefs)
```

- **Hands:** [MongLong0214/logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp) drives Logic through MCU, Accessibility, AppleScript and MIDI.
- **Ears (this repo):** `analyse_bounce` measures a bounced WAV (loudness, peak, crest factor, stereo width, band balance), so Claude can check its work instead of mixing blind. `read_brief` loads a YAML mix brief.
- **Rules:** the ears server gives Claude its mix-engineer working rules automatically. It reads before writing, saves first, makes small moves, never deletes, respects do-not-touch, and ends with a change log.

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
pytest                   # should say 2 passed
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

## Using it

Open a **copy** of your session in Logic with the Mixer window showing, then chat:

- *"List my tracks and their fader and pan settings. Don't change anything."* (do this first, as a connection test)
- *"Turn the lead vocal up 1 dB."*
- *"Read my brief at ~/logic-mix-agent/briefs/example.yaml and mix to it."*
- *"I bounced it to ~/Music/Bounces/song_v1.wav. Check it against the brief's targets."*

## Optional: standalone CLI (API key, pay per use)

For scripting or running unattended there is also a `logic-mix` command built on the Claude Agent SDK. It needs an `ANTHROPIC_API_KEY`:
```bash
pip install -e ".[api]"
cp .env.example .env     # add key
logic-mix -i
```

## Roadmap

- [x] Plain-language mixing moves in a live Logic session
- [x] Ears v1: loudness / peak / crest / width / band-balance analysis
- [x] YAML mix briefs
- [ ] Closed loop: Claude triggers the bounce itself, analyses it and refines
- [ ] Reference-track matching
- [ ] Per-genre / per-artist mix profiles

## Known limits

Logic has no official API. Plugin control is limited to what the MCP server can reach through the UI, and moves can fail if Logic's windows are in an unexpected state. Keep Logic in front and the Mixer open while Claude works.
