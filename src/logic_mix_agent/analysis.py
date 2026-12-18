"""The agent's "ears": measure audio so Claude can hear problems, not guess.

Works on bounced files and on live captures. Everything returns plain dicts of
numbers plus time-stamped events, so Claude can say *where* a problem is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyloudnorm as pyln
import soundfile as sf

# Broad balance bands (name, low Hz, high Hz)
BANDS = [
    ("sub", 20, 60),
    ("low", 60, 250),
    ("low_mid", 250, 800),
    ("mid", 800, 2500),
    ("presence", 2500, 6000),
    ("air", 6000, 20000),
]

# Finer bands for masking / reference matching (third-octave-ish, 24 bands)
FINE_EDGES = np.geomspace(40, 16000, 25)

FRAME = 2048
HOP = 1024


# ---------------------------------------------------------------- helpers

def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))


def _pdb(x) -> np.ndarray:
    return 10 * np.log10(np.maximum(x, 1e-20))


def load(path: str | Path) -> tuple[np.ndarray, int]:
    audio, sr = sf.read(str(Path(path).expanduser()), always_2d=True)
    return audio.astype(np.float64), sr


def _stft_power(mono: np.ndarray, sr: int):
    if len(mono) < FRAME:
        mono = np.pad(mono, (0, FRAME - len(mono)))
    frames = np.lib.stride_tricks.sliding_window_view(mono, FRAME)[::HOP]
    power = np.abs(np.fft.rfft(frames * np.hanning(FRAME), axis=1)) ** 2
    freqs = np.fft.rfftfreq(FRAME, 1 / sr)
    times = np.arange(len(frames)) * HOP / sr
    return power, freqs, times


def _band(power, freqs, lo, hi):
    return power[:, (freqs >= lo) & (freqs < hi)].sum(axis=1)


def _events(times, flags, excess, frame_s, min_len=1, max_events=8):
    """Group consecutive flagged frames into (start, end, peak_excess) events."""
    events, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                seg = excess[start:i]
                events.append({
                    "start_s": round(float(times[start]), 2),
                    "end_s": round(float(times[i - 1] + frame_s), 2),
                    "peak_excess_db": round(float(seg.max()), 1),
                })
            start = None
    events.sort(key=lambda e: -e["peak_excess_db"])
    return events[:max_events], len(events)


def _fine_spectrum(mono, sr):
    power, freqs, _ = _stft_power(mono, sr)
    spec = power.mean(axis=0)
    out = []
    for lo, hi in zip(FINE_EDGES[:-1], FINE_EDGES[1:]):
        out.append(spec[(freqs >= lo) & (freqs < hi)].sum())
    out = np.array(out)
    return _pdb(out / max(out.sum(), 1e-20))


def _fine_labels():
    return [f"{int(lo)}-{int(hi)} Hz" for lo, hi in zip(FINE_EDGES[:-1], FINE_EDGES[1:])]


# ---------------------------------------------------------------- detectors

def detect_harshness(mono, sr, threshold_db=4.0):
    """Moments where 2-5 kHz jumps above its usual level relative to the mids."""
    power, freqs, times = _stft_power(mono, sr)
    harsh = _band(power, freqs, 2000, 5000)
    ref = _band(power, freqs, 500, 2000)
    total = power.sum(axis=1)
    ratio = _pdb(harsh) - _pdb(ref)
    loud = _pdb(total) > _pdb(total).max() - 25
    base = float(np.median(ratio[loud])) if loud.any() else 0.0
    excess = ratio - base
    flags = (excess > threshold_db) & loud
    events, count = _events(times, flags, excess, FRAME / sr, min_len=2)
    sel = flags if flags.any() else loud
    band = (freqs >= 2000) & (freqs < 5000)
    peak_hz = float(freqs[band][np.argmax(power[sel][:, band].mean(axis=0))]) if sel.any() else None
    return {
        "harsh_vs_mid_baseline_db": round(base, 1),
        "harsh_moments": count,
        "harsh_percent_of_time": round(100 * flags.sum() / max(loud.sum(), 1), 1),
        "worst_frequency_hz": None if peak_hz is None else round(peak_hz),
        "worst_moments": events,
    }


def detect_sibilance(mono, sr, threshold_db=6.0):
    """Short bursts of 5-10 kHz energy (esses, cymbal splash)."""
    power, freqs, times = _stft_power(mono, sr)
    sib = _band(power, freqs, 5000, 10000)
    ref = _band(power, freqs, 500, 2000)
    total = power.sum(axis=1)
    ratio = _pdb(sib) - _pdb(ref)
    loud = _pdb(total) > _pdb(total).max() - 30
    base = float(np.median(ratio[loud])) if loud.any() else 0.0
    excess = ratio - base
    flags = (excess > threshold_db) & loud
    events, count = _events(times, flags, excess, FRAME / sr, min_len=1)
    dur = len(mono) / sr
    return {
        "sibilant_bursts": count,
        "bursts_per_minute": round(count / max(dur / 60, 1e-9), 1),
        "worst_bursts": events,
    }


def speech_clarity(mono, sr):
    """Proxy for intelligibility: presence (1-4 kHz) vs mud (200-500 Hz)."""
    power, freqs, _ = _stft_power(mono, sr)
    spec = power.mean(axis=0)
    mud = spec[(freqs >= 200) & (freqs < 500)].sum()
    pres = spec[(freqs >= 1000) & (freqs < 4000)].sum()
    boom = spec[(freqs >= 80) & (freqs < 200)].sum()
    return {
        "presence_minus_mud_db": round(float(_pdb(pres) - _pdb(mud)), 1),
        "presence_minus_boom_db": round(float(_pdb(pres) - _pdb(boom)), 1),
        "note": "Higher is clearer. For spoken word, a negative presence_minus_mud usually reads as muffled.",
    }


def loudness_range(audio, sr):
    """Approximate LRA from 3 s short-term loudness windows."""
    win, hop = 3 * sr, sr
    if len(audio) < win:
        return None
    meter = pyln.Meter(sr)
    vals = []
    for s in range(0, len(audio) - win + 1, hop):
        try:
            v = meter.integrated_loudness(audio[s:s + win])
        except ValueError:
            continue
        if np.isfinite(v) and v > -70:
            vals.append(v)
    if len(vals) < 3:
        return None
    lo, hi = np.percentile(vals, [10, 95])
    return round(float(hi - lo), 1)


# ---------------------------------------------------------------- reports

def analyse_signal(audio: np.ndarray, sr: int, label: str = "") -> dict[str, Any]:
    if audio.ndim == 1:
        audio = audio[:, None]
    mono = audio.mean(axis=1)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    rms = float(np.sqrt(np.mean(mono**2))) if mono.size else 0.0

    meter = pyln.Meter(sr)
    try:
        lufs = float(meter.integrated_loudness(audio))
    except ValueError:
        lufs = float("nan")

    power, freqs, _ = _stft_power(mono, sr)
    spec = power.mean(axis=0)
    total = float(spec[(freqs >= 20) & (freqs <= 20000)].sum()) or 1e-12
    bands = {
        n: round(float(_pdb(spec[(freqs >= lo) & (freqs < hi)].sum() / total)), 1)
        for n, lo, hi in BANDS
    }

    width = None
    if audio.shape[1] > 1:
        side = (audio[:, 0] - audio[:, 1]) / 2
        width = round(_db(float(np.sqrt(np.mean(side**2)))) - _db(rms), 1)

    return {
        "source": label,
        "sample_rate": sr,
        "duration_s": round(len(audio) / sr, 2),
        "integrated_lufs": None if not np.isfinite(lufs) else round(lufs, 1),
        "loudness_range_lu": loudness_range(audio, sr),
        "sample_peak_dbfs": round(_db(peak), 1),
        "crest_factor_db": round(_db(peak) - _db(rms), 1),
        "clipping": peak >= 0.999,
        "silent": peak < 1e-4,
        "band_balance_db_rel_total": bands,
        "side_to_mid_db": width,
        "harshness": detect_harshness(mono, sr),
        "sibilance": detect_sibilance(mono, sr),
        "speech_clarity": speech_clarity(mono, sr),
    }


def analyse_file(path: str | Path) -> dict[str, Any]:
    audio, sr = load(path)
    return analyse_signal(audio, sr, str(path))


def compare_masking(path_a: str | Path, path_b: str | Path, top: int = 5) -> dict[str, Any]:
    """Where do two sources fight? Bands where both are strong in their own spectrum."""
    a, sra = load(path_a)
    b, srb = load(path_b)
    sa = _fine_spectrum(a.mean(axis=1), sra)
    sb = _fine_spectrum(b.mean(axis=1), srb)
    ra, rb = sa - sa.max(), sb - sb.max()  # 0 dB = each source's strongest band
    overlap = np.minimum(ra, rb)  # high only if BOTH are strong there
    labels = _fine_labels()
    order = np.argsort(-overlap)[:top]
    return {
        "a": str(path_a),
        "b": str(path_b),
        "clash_bands": [
            {"band": labels[i], "a_db_from_own_peak": round(float(ra[i]), 1),
             "b_db_from_own_peak": round(float(rb[i]), 1),
             "severity": "high" if overlap[i] > -6 else "medium" if overlap[i] > -12 else "low"}
            for i in order
        ],
        "note": "Carve the less important source (EQ dip or dynamic EQ keyed from the other) in high-severity bands.",
    }


def compare_to_reference(mix_path: str | Path, ref_path: str | Path) -> dict[str, Any]:
    """How the mix differs from a reference track, after matching loudness."""
    m = analyse_file(mix_path)
    r = analyse_file(ref_path)
    ma, msr = load(mix_path)
    ra, rsr = load(ref_path)
    fm = _fine_spectrum(ma.mean(axis=1), msr)
    fr = _fine_spectrum(ra.mean(axis=1), rsr)
    diff = fm - fr
    labels = _fine_labels()
    order = np.argsort(-np.abs(diff))[:6]
    broad = {k: round(m["band_balance_db_rel_total"][k] - r["band_balance_db_rel_total"][k], 1)
             for k in m["band_balance_db_rel_total"]}
    return {
        "loudness_difference_lu": None if m["integrated_lufs"] is None or r["integrated_lufs"] is None
        else round(m["integrated_lufs"] - r["integrated_lufs"], 1),
        "crest_difference_db": round(m["crest_factor_db"] - r["crest_factor_db"], 1),
        "width_difference_db": None if m["side_to_mid_db"] is None or r["side_to_mid_db"] is None
        else round(m["side_to_mid_db"] - r["side_to_mid_db"], 1),
        "broad_band_difference_db": broad,
        "biggest_differences": [
            {"band": labels[i], "mix_minus_ref_db": round(float(diff[i]), 1)} for i in order
        ],
        "note": "Positive = mix has more of that band than the reference (tonal balance, loudness-normalised).",
    }
