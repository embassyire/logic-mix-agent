"""The agent's "ears": measure a bounced mix so it can check its own work."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyloudnorm as pyln
import soundfile as sf

# (name, low Hz, high Hz)
BANDS = [
    ("sub", 20, 60),
    ("low", 60, 250),
    ("low_mid", 250, 800),
    ("mid", 800, 2500),
    ("presence", 2500, 6000),
    ("air", 6000, 20000),
]


def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))


def analyse_file(path: str | Path) -> dict[str, Any]:
    audio, sr = sf.read(str(Path(path).expanduser()), always_2d=True)
    audio = audio.astype(np.float64)
    mono = audio.mean(axis=1)

    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(mono**2)))

    meter = pyln.Meter(sr)
    try:
        lufs = float(meter.integrated_loudness(audio))
    except ValueError:  # file shorter than the 400 ms gating block
        lufs = float("nan")

    # Long-term spectrum via averaged FFT frames
    n = 8192
    if len(mono) < n:
        mono = np.pad(mono, (0, n - len(mono)))
    hop = n // 2
    frames = np.lib.stride_tricks.sliding_window_view(mono, n)[::hop]
    spec = np.mean(np.abs(np.fft.rfft(frames * np.hanning(n), axis=1)) ** 2, axis=0)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    total = float(spec[(freqs >= 20) & (freqs <= 20000)].sum()) or 1e-12
    bands = {
        name: round(10 * np.log10(max(spec[(freqs >= lo) & (freqs < hi)].sum() / total, 1e-12)), 1)
        for name, lo, hi in BANDS
    }

    side = (audio[:, 0] - audio[:, 1]) / 2 if audio.shape[1] > 1 else np.zeros(1)
    width = _db(float(np.sqrt(np.mean(side**2)))) - _db(rms) if audio.shape[1] > 1 else None

    return {
        "file": str(path),
        "sample_rate": sr,
        "duration_s": round(len(audio) / sr, 2),
        "integrated_lufs": round(lufs, 1),
        "sample_peak_dbfs": round(_db(peak), 1),
        "crest_factor_db": round(_db(peak) - _db(rms), 1),
        "band_balance_db_rel_total": bands,
        "side_to_mid_db": None if width is None else round(width, 1),
        "clipping": peak >= 0.999,
    }
