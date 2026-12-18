# Live listening setup (one time, ~10 minutes)

Claude listens to the mix through **BlackHole**, a free virtual audio device. Logic plays to your speakers *and* BlackHole at the same time, and the `listen` tool records from BlackHole.

## 1. Install BlackHole

```bash
brew install blackhole-2ch
```

If "BlackHole 2ch" doesn't show up in step 2, restart your Mac.

## 2. Make a Multi-Output Device

1. Open **Audio MIDI Setup** (Applications → Utilities).
2. Click **+** at the bottom left → **Create Multi-Output Device**.
3. Tick your normal output **first** (your interface or speakers), then tick **BlackHole 2ch**.
4. Make your interface the **Primary/Clock source**, and tick **Drift Correction** next to BlackHole.
5. Double-click the device name and call it `Logic + Claude`.

## 3. Point Logic at it

Logic Pro → Settings → Audio → Devices → **Output Device: Logic + Claude**.

You'll still hear everything through your interface. (Mac volume keys don't work on a Multi-Output Device, so use your interface's volume.)

To go back to normal, set Logic's output to your interface again.

## 4. Allow Terminal to record

The first time Claude listens, macOS asks whether **Terminal** may use the **microphone**. Click **Allow**. That's how macOS labels recording from BlackHole. If you missed it: System Settings → Privacy & Security → Microphone → turn on Terminal.

## 5. Test

In Claude Code:

> *"List my audio inputs."* (BlackHole 2ch should be there)

> *"Play from bar 20 and listen for 10 seconds, then tell me how the mix measures."*

If the result says the capture is **silent**, Logic isn't playing or its output isn't set to the Multi-Output Device.

## How Claude uses it

- **"The vocal is harsh in the chorus"** → Claude plays the chorus, listens, finds the harsh moments and the exact frequency, makes a move, then listens again to confirm.
- **"Are the keys masking the preacher?"** → Claude solos each, records both, runs `check_masking`, then restores your solos.
- **"Compare with this reference"** → give it a WAV path; it compares loudness, dynamics, width and tonal balance.

Captures are saved in `~/logic-mix-agent-captures/`. Delete them whenever you like.
