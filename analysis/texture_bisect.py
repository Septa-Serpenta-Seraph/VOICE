#!/usr/bin/env python3
"""Find the 4-10 Hz tremolo. A sustained vowel with NO segments already carries it (mod4-10
0.756 against azelma's 0.082), so it is in the post-stage, not in the consonants. Toggle the
stages on one sustained vowel and watch the modulation energy.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
import scipy.ndimage as ndi  # noqa: E402
from render_plan import RenderPlan, Segment, Style, SR  # noqa: E402

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
OUT = "/mnt/data/texture_bisect"
os.makedirs(OUT, exist_ok=True)


def sustained(vowel="u", dur=1.5, **ov):
    plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
    plan.segments = [Segment(i=0, phone=vowel, kind="vowel", t0=0.0, t1=dur, word=0, syll=0,
                             stress=1, voiced=True,
                             targets={"F1": 454, "F2": 1095, "F3": 2670, "F4": 3100})]
    return pp.render_plan_v3(plan, genome, overrides=ov or None)


def mods(y, sr=SR, win_ms=50, hop_ms=5):
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
    y = y / (np.max(np.abs(y)) + 1e-12)
    win, hop = int(win_ms * 16), int(hop_ms * 16)
    n = 1 + (len(y) - win) // hop
    env = np.array([np.sqrt(np.mean(y[i * hop:i * hop + win] ** 2)) for i in range(n)])
    db = 20 * np.log10(env + 1e-9)
    rel = db - np.median(db)
    spec = np.abs(np.fft.rfft(rel - rel.mean()))
    freqs = np.fft.rfftfreq(len(rel), hop_ms / 1000)
    def band(lo, hi):
        m = (freqs >= lo) & (freqs < hi)
        return float(np.sum(spec[m] ** 2))
    tot = band(0.5, 25) + 1e-12
    return (round(band(4, 10) / tot, 3), round(band(10, 20) / tot, 3),
            round(band(1, 4) / tot, 3), round(float(np.percentile(db, 90) - np.percentile(db, 10)), 2))


real_tilt, real_sub, real_ap, real_g = (pp.apply_fixed_tilt, pp.pitch_locked_sub_bass,
                                        pp.aperiodicity_with_voicing, ndi.gaussian_filter1d)
zero_sub = lambda *a, **k: np.zeros(len(a[0])) if a else np.zeros(1)

VARIANTS = {
    "as_is": {},
    "sub_bass_off (effect_scale)": {"effect_scale": {"sub_bass": 0.0}},
}
print(f"{'variant':<30} {'mod4-10':>8} {'mod10-20':>9} {'mod1-4':>7} {'spread dB':>10}")
for tag, ov in VARIANTS.items():
    y = sustained(**ov)
    sf.write(f"{OUT}/{tag.split()[0]}.wav", (np.clip(y, -1, 1) * 32767).astype(np.int16), SR)
    m4, m10, m1, spread = mods(y)
    print(f"{tag:<30} {m4:8.3f} {m10:9.3f} {m1:7.3f} {spread:10.2f}")

# harder removal: monkeypatch the stage itself out
for tag, patch in (("tilt_off", ("tilt", lambda *a, **k: a[0])),
                   ("sub_bass_removed", ("sub", zero_sub)),
                   ("aperiodicity_off", ("ap", lambda sig, *a, **k: sig)),
                   ("gauss_masks_off", ("g", None))):
    pp.apply_fixed_tilt, pp.pitch_locked_sub_bass, pp.aperiodicity_with_voicing = real_tilt, real_sub, real_ap
    ndi.gaussian_filter1d = real_g
    kind, fn = patch
    if kind == "tilt":
        pp.apply_fixed_tilt = fn
    elif kind == "sub":
        pp.pitch_locked_sub_bass = fn
    elif kind == "ap":
        pp.aperiodicity_with_voicing = fn
    else:
        ndi.gaussian_filter1d = lambda x, sigma=1, *a, **k: x
    y = sustained()
    m4, m10, m1, spread = mods(y)
    print(f"{tag:<30} {m4:8.3f} {m10:9.3f} {m1:7.3f} {spread:10.2f}")
pp.apply_fixed_tilt, pp.pitch_locked_sub_bass, pp.aperiodicity_with_voicing = real_tilt, real_sub, real_ap
ndi.gaussian_filter1d = real_g

# and what does the sub-bass layer look like on its own?
sub = real_sub(np.full(int(1.5 * SR), 190.0), SR, level_db=float(genome["effects"]["sub_bass"]["level_db"]),
               lfo_hz=4.0, lfo_depth_pct=0.9, reference_peak=1.0)
print(f"\nsub-bass layer alone: rms {float(np.sqrt(np.mean(sub**2))):.5f}, "
      f"peak {float(np.max(np.abs(sub))):.5f}, genome level_db "
      f"{genome['effects']['sub_bass']['level_db']}")
