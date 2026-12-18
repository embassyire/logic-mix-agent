"""Live listening: record what Logic is playing through a virtual audio device.

Logic's output goes to a Multi-Output Device (your speakers + BlackHole 2ch),
so you keep hearing the mix while the agent records it from BlackHole.
See docs/LIVE_LISTENING.md for the one-time setup.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf

DEFAULT_DEVICE = os.getenv("LOGIC_MIX_CAPTURE_DEVICE", "BlackHole 2ch")
CAPTURE_DIR = Path(os.getenv("LOGIC_MIX_CAPTURE_DIR", "~/logic-mix-agent-captures")).expanduser()
MAX_SECONDS = 120


def _sd():
    try:
        import sounddevice as sd
    except OSError as e:  # PortAudio missing
        raise RuntimeError(f"Audio capture unavailable: {e}") from e
    return sd


def list_inputs() -> list[dict]:
    sd = _sd()
    return [
        {"index": i, "name": d["name"], "channels": d["max_input_channels"],
         "default_samplerate": int(d["default_samplerate"])}
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0
    ]


def find_device(name: str | None = None) -> int:
    name = (name or DEFAULT_DEVICE).lower()
    inputs = list_inputs()
    for dev in inputs:  # exact name first, so "BlackHole 2ch" never picks "BlackHole 16ch"
        if dev["name"].lower() == name:
            return dev["index"]
    for dev in inputs:
        if name in dev["name"].lower():
            return dev["index"]
    names = ", ".join(d["name"] for d in list_inputs()) or "none"
    raise RuntimeError(
        f"No input device matching '{name}'. Available inputs: {names}. "
        "Install BlackHole 2ch and set Logic's output to a Multi-Output Device (docs/LIVE_LISTENING.md)."
    )


SIGNAL_THRESHOLD = 10 ** (-50 / 20)  # -50 dBFS counts as "playing"


def wait_for_signal(timeout: float, device: str | None = None, poll: float = 0.25) -> float:
    """Block until audio appears on the device (the user pressed play). Returns seconds waited."""
    sd = _sd()
    idx = find_device(device)
    info = sd.query_devices(idx)
    sr = int(info["default_samplerate"])
    ch = min(2, info["max_input_channels"])
    waited = 0.0
    while waited < timeout:
        chunk = sd.rec(int(poll * sr), samplerate=sr, channels=ch, device=idx, dtype="float32")
        sd.wait()
        waited += poll
        if np.max(np.abs(chunk)) > SIGNAL_THRESHOLD:
            return waited
    raise RuntimeError(
        f"No audio within {timeout:.0f} s. Press play in Logic, and check Logic's output is set "
        "to the Multi-Output Device that includes BlackHole 2ch."
    )


def record(seconds: float, device: str | None = None, label: str = "capture") -> tuple[Path, np.ndarray, int]:
    """Record `seconds` of audio, save it as a WAV, return (path, audio, sample_rate)."""
    sd = _sd()
    seconds = float(min(max(seconds, 1), MAX_SECONDS))
    idx = find_device(device)
    info = sd.query_devices(idx)
    sr = int(info["default_samplerate"])
    ch = min(2, info["max_input_channels"])
    audio = sd.rec(int(seconds * sr), samplerate=sr, channels=ch, device=idx, dtype="float32")
    sd.wait()
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)[:40] or "capture"
    path = CAPTURE_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}_{safe}.wav"
    sf.write(path, audio, sr)
    return path, audio.astype(np.float64), sr
