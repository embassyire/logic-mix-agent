import numpy as np
import soundfile as sf

from logic_mix_agent.analysis import analyse_file
from logic_mix_agent.brief import brief_to_prompt, load_brief


def test_analyse_sine(tmp_path):
    sr = 48000
    t = np.arange(sr * 3) / sr
    tone = 0.5 * np.sin(2 * np.pi * 100 * t)  # 100 Hz, -6 dBFS peak
    stereo = np.stack([tone, tone], axis=1)
    path = tmp_path / "sine.wav"
    sf.write(path, stereo, sr)

    r = analyse_file(path)
    assert abs(r["sample_peak_dbfs"] - (-6.0)) < 0.2
    assert abs(r["crest_factor_db"] - 3.0) < 0.2  # sine crest factor ≈ 3 dB
    bands = r["band_balance_db_rel_total"]
    assert max(bands, key=bands.get) == "low"  # 100 Hz lives in the low band
    assert r["side_to_mid_db"] < -100  # identical channels: no width
    assert r["clipping"] is False


def test_example_brief_renders():
    prompt = brief_to_prompt(load_brief("briefs/example.yaml"))
    assert "Lead Vox" in prompt
    assert "Do not touch" in prompt
    assert "Stereo Out" in prompt
