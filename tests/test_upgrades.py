import sys
import types

import numpy as np
import pytest
import soundfile as sf

from logic_mix_agent import analysis, capture, controls, faders

SR = 44100
rng = np.random.default_rng(0)


def bandnoise(seconds, lo, hi, amp):
    n = int(seconds * SR)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    spec[(f < lo) | (f > hi)] = 0
    x = np.fft.irfft(spec, n)
    return amp * x / np.max(np.abs(x))


def base_mix(seconds=8):
    return bandnoise(seconds, 80, 12000, 0.2)


# ---------------------------------------------------------------- ears

def test_harshness_found_at_right_time():
    x = base_mix()
    s, e = int(3.0 * SR), int(4.0 * SR)
    x[s:e] += bandnoise(1.0, 2800, 3600, 0.25)
    h = analysis.detect_harshness(x, SR)
    assert h["harsh_moments"] >= 1
    worst = h["worst_moments"][0]
    assert 2.7 <= worst["start_s"] <= 3.3 and 3.7 <= worst["end_s"] <= 4.3
    assert 2700 <= h["worst_frequency_hz"] <= 3700


def test_clean_mix_has_little_harshness():
    h = analysis.detect_harshness(base_mix(), SR)
    assert h["harsh_percent_of_time"] < 5


def test_sibilance_bursts_counted():
    x = base_mix()
    for t in (1.0, 2.5, 4.0, 5.5):
        s = int(t * SR)
        x[s:s + int(0.12 * SR)] += bandnoise(0.12, 6000, 9000, 0.4)
    sib = analysis.detect_sibilance(x, SR)
    assert sib["sibilant_bursts"] >= 4


def test_speech_clarity_prefers_presence():
    muddy = bandnoise(4, 200, 500, 0.3) + bandnoise(4, 1000, 4000, 0.05)
    clear = bandnoise(4, 200, 500, 0.05) + bandnoise(4, 1000, 4000, 0.3)
    assert (analysis.speech_clarity(clear, SR)["presence_minus_mud_db"]
            > analysis.speech_clarity(muddy, SR)["presence_minus_mud_db"] + 10)


def test_masking_and_reference(tmp_path):
    a = bandnoise(4, 150, 400, 0.3) + bandnoise(4, 3000, 5000, 0.02)
    b = bandnoise(4, 180, 350, 0.3) + bandnoise(4, 6000, 9000, 0.02)
    pa, pb = tmp_path / "a.wav", tmp_path / "b.wav"
    sf.write(pa, a, SR)
    sf.write(pb, b, SR)
    m = analysis.compare_masking(pa, pb)
    top = m["clash_bands"][0]
    lo = int(top["band"].split("-")[0])
    assert 120 <= lo <= 400 and top["severity"] == "high"

    bright = base_mix() + bandnoise(8, 6000, 12000, 0.2)
    pm, pr = tmp_path / "mix.wav", tmp_path / "ref.wav"
    sf.write(pm, bright, SR)
    sf.write(pr, base_mix(), SR)
    r = analysis.compare_to_reference(pm, pr)
    assert r["broad_band_difference_db"]["air"] > 1


def test_full_report_fields():
    st = np.stack([base_mix(), base_mix()], axis=1)
    r = analysis.analyse_signal(st, SR, "x")
    for k in ("integrated_lufs", "loudness_range_lu", "harshness", "sibilance", "speech_clarity"):
        assert k in r
    assert r["silent"] is False


# ---------------------------------------------------------------- capture

def test_listen_records_and_saves(tmp_path, monkeypatch):
    fake = types.SimpleNamespace(
        query_devices=lambda i=None: (
            [{"name": "MacBook Mic", "max_input_channels": 1, "default_samplerate": 48000},
             {"name": "BlackHole 16ch", "max_input_channels": 16, "default_samplerate": 48000},
             {"name": "BlackHole 2ch", "max_input_channels": 2, "default_samplerate": 48000}]
            if i is None else {"name": "BlackHole 2ch", "max_input_channels": 2, "default_samplerate": 48000}),
        rec=lambda n, samplerate, channels, device, dtype: np.full((n, channels), 0.1, dtype="float32"),
        wait=lambda: None,
    )
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    monkeypatch.setattr(capture, "CAPTURE_DIR", tmp_path)
    assert capture.find_device() == 2  # 2ch, not 16ch
    assert capture.find_device("blackhole 16") == 1
    path, audio, sr = capture.record(2, label="chorus vox!")
    assert path.exists() and path.parent == tmp_path and "chorus_vox_" in path.name
    assert audio.shape == (96000, 2) and sr == 48000


def test_missing_device_message(monkeypatch):
    fake = types.SimpleNamespace(query_devices=lambda i=None: [
        {"name": "MacBook Mic", "max_input_channels": 1, "default_samplerate": 48000}])
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    with pytest.raises(RuntimeError, match="BlackHole"):
        capture.find_device()


# ---------------------------------------------------------------- faders

def test_fader_conversion(tmp_path, monkeypatch):
    monkeypatch.setattr(faders, "STATE_DIR", tmp_path)
    assert faders.position_to_db(0.758)["db"] == 0.0
    assert faders.position_to_db(0.700)["db"] == -2.2
    assert faders.position_to_db(0.3)["confidence"].startswith("low")
    back = faders.db_to_position(-1.0)["position"]
    assert abs(faders.position_to_db(back)["db"] - (-1.0)) < 0.15
    faders.add_point(0.4, -16.0)
    assert faders.position_to_db(0.4)["db"] == -16.0


# ---------------------------------------------------------------- controls

class FakePort:
    def __init__(self, name):
        self.name, self.sent = name, []

    def send(self, msg):
        self.sent.append((msg.channel, msg.control, msg.value))


@pytest.fixture
def ctl(tmp_path, monkeypatch):
    monkeypatch.setattr(controls, "STATE_DIR", tmp_path)
    monkeypatch.setattr(controls.time, "sleep", lambda s: None)
    smap = tmp_path / "map.yaml"
    smap.write_text(open("strip_map.example.yaml").read())
    ports = []
    controls.MidiOut.set_backend(lambda n: ports.append(FakePort(n)) or ports[-1])
    yield str(smap), ports
    controls.MidiOut.set_backend(None)


def test_example_map_is_valid(ctl):
    path, _ = ctl
    listing = controls.list_controls(path)
    assert "harsh_cut" in listing["tracks"]["-SPEECH BUSS-"]
    assert listing["tracks"]["-SPEECH BUSS-"]["deess"]["last_sent"] is None


def test_set_and_nudge(ctl):
    path, ports = ctl
    r = controls.set_control("-SPEECH BUSS-", "harsh_cut", -9, path)
    assert r["midi"] == {"channel": 1, "cc": 20, "value": 64}
    assert ports[0].name == "Logic Mix Agent" and ports[0].sent[-1] == (0, 20, 64)
    r2 = controls.nudge_control("speech buss", "harsh_cut", -3, path)  # forgiving name
    assert r2["old"] == r["new"] and r2["new"] < r["new"]
    r3 = controls.set_control("-SPEECH BUSS-", "harsh_cut", -40, path)
    assert r3["clamped"] and r3["new"] == -18.0


def test_nudge_uses_default_then_learn(ctl, monkeypatch):
    path, ports = ctl
    r = controls.nudge_control("-LEADS BUSS-", "air", 1.5, path)
    assert r["new"] == pytest.approx(1.5, abs=0.1) and ports[0].sent[-1][0] == 1  # channel 2
    clock = iter(range(0, 1000))
    monkeypatch.setattr(controls.time, "monotonic", lambda: next(clock))  # each call = +1 s
    learned = controls.learn_control("-BGV BUSS-", "deess", path, seconds=3)
    assert learned["parked_at"] == pytest.approx(-20, abs=0.5)
    assert len(ports[0].sent) > 50


def test_map_rejects_duplicate_cc(ctl, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("tracks:\n  A: {channel: 1, controls: {x: {cc: 5, min: 0, max: 1}, y: {cc: 5, min: 0, max: 1}}}\n")
    with pytest.raises(controls.ControlError, match="reuses"):
        controls.load_map(str(bad))


def test_unknown_control_message(ctl):
    path, _ = ctl
    with pytest.raises(controls.ControlError, match="Mapped"):
        controls.set_control("-SPEECH BUSS-", "nope", 1, path)


def test_wait_for_signal(monkeypatch):
    calls = {"n": 0}

    def rec(n, samplerate, channels, device, dtype):
        calls["n"] += 1
        level = 0.0 if calls["n"] < 4 else 0.2  # silence, then the user presses play
        return np.full((n, channels), level, dtype="float32")

    fake = types.SimpleNamespace(
        query_devices=lambda i=None: (
            [{"name": "BlackHole 2ch", "max_input_channels": 2, "default_samplerate": 48000}]
            if i is None else {"name": "BlackHole 2ch", "max_input_channels": 2, "default_samplerate": 48000}),
        rec=rec, wait=lambda: None)
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    assert capture.wait_for_signal(5) == pytest.approx(1.0)
    calls["n"] = -100
    with pytest.raises(RuntimeError, match="press play|Press play"):
        capture.wait_for_signal(1)
