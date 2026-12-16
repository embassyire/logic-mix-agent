# logic-mix-agent

An AI mixing assistant that works **inside your Logic Pro project**. You describe the mix you want in plain English, or write it in a brief file. The agent then sets faders, pans, sends and plugin settings on your session through a Logic Pro MCP server. Everything stays editable in Logic.

```
"Vocal should sit on top but not feel pasted on. Drums punchy, bass tight
 under the kick, guitars wide. Leave the master bus alone."
```

## How it works

```
 you ──► logic-mix CLI ──► Claude (Agent SDK) ──► Logic Pro MCP server ──► Logic Pro
                                   │
                                   └──► "ears" tool: analyses a bounced mix
                                        (loudness, peak, crest factor, tonal balance)
```

- **Hands:** a Logic Pro MCP server (default: [MongLong0214/logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp)) drives Logic through MCU, Accessibility, AppleScript and MIDI.
- **Brain:** Claude, given a mixing-engineer system prompt and your brief.
- **Ears:** `analyse_bounce`, a built-in tool that measures a bounced WAV so the agent can check its work instead of mixing blind.

## Setup (macOS, Apple silicon)

1. **Install the Logic Pro MCP server**
   ```bash
   brew tap MongLong0214/logic-pro-mcp https://github.com/MongLong0214/logic-pro-mcp
   brew install logic-pro-mcp
   LogicProMCP --check-permissions
   ```
   Grant **Accessibility** and **Automation** access to your terminal under System Settings → Privacy & Security. Follow that repo's README for the control-surface (MCU) setup.

2. **Install this project**
   ```bash
   git clone https://github.com/embassyire/logic-mix-agent.git
   cd logic-mix-agent
   python3 -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev]"
   cp .env.example .env   # add your ANTHROPIC_API_KEY
   ```

## Usage

Open your session in Logic first. **Save a copy before you start.** The agent asks Logic to save, but an undo history is not a backup.

```bash
# one-shot instruction
logic-mix "bring the lead vocal up 2 dB and pan the guitars 60 L/R"

# work from a brief file
logic-mix --brief briefs/example.yaml

# interactive session: keep giving notes until it sounds right
logic-mix -i
```

To let the agent "listen", bounce the mix (File → Bounce → Project) to a WAV and tell it the path:
`check my bounce at ~/Music/Bounces/song_v1.wav`.

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Required |
| `LOGIC_MCP_COMMAND` | `LogicProMCP` | Command that starts the MCP server |
| `LOGIC_MCP_ARGS` | *(empty)* | Extra args, space-separated |
| `LOGIC_MIX_MODEL` | *(SDK default)* | Claude model to use |
| `LOGIC_MIX_MAX_TURNS` | `60` | Safety cap on agent steps per request |

## Roadmap

- [x] **Phase 1:** plain-language mixing moves in a live Logic session
- [x] Ears v1: loudness / peak / crest / band-balance analysis of a bounce
- [ ] **Phase 2:** closed loop, where the agent triggers a bounce itself, analyses it and refines
- [ ] Reference-track matching (compare tonal balance against a commercial track)
- [ ] Per-genre and per-artist mix profiles
- [ ] Change log written to a file per session, so every move can be undone by hand

## Known limits

Logic has no official API. Plugin control is limited to what the MCP server can reach through the UI, and moves can fail if Logic's windows are in an unexpected state. Keep Logic in front and the Mixer window open while the agent works.
