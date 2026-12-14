#!/usr/bin/env python3
"""Is the choppiness the SEGMENTS or the SOURCE?

Adora can understand the lines now and still hears a hand going over the mouth. Envelope sweep at
50 ms (>=10 glottal periods) shows the sentences carry 4-20 Hz modulation energy that azelma does
not. Two candidates: the alternation between vowel and consonant segments, or something in the
source itself. Test: one sustained vowel through the full render path tells them apart.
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
from render_plan import RenderPlan, Segment, Style, SR, build_plan  # noqa: E402

OUT = "/mnt/data/texture_test"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))


def sustained_vowel(vowel="u", dur=1.5, f1=454, f2=1095, f3=2670):
    plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
    plan.segments = [Segment(i=0, phone=vowel, kind="vowel", t0=0.0, t1=dur, word=0, syll=0,
                             stress=1, voiced=True,
                             targets={"F1": f1, "F2": f2, "F3": f3, "F4": 3100})]
    return pp.render_plan_v3(plan, genome)


def mods(y, sr, win_ms=50, hop_ms=5):
    if y.ndim > 1:
        y = y.mean(1)
    if sr != 16000:
        y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
        sr = 16000
    y = y / (np.max(np.abs(y)) + 1e-12)
    win, hop = int(win_ms * sr / 1000), int(hop_ms * sr / 1000)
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
    # envelope spread: how much the loudness moves at all
    return {"p10": float(np.percentile(db, 10)), "p90": float(np.percentile(db, 90)),
            "spread_db": float(np.percentile(db, 90) - np.percentile(db, 10)),
            "mod_4_10": round(band(4, 10) / tot, 3), "mod_10_20": round(band(10, 20) / tot, 3)}


# render the candidates
sust = sustained_vowel()
sf.write(f"{OUT}/sustained_u.wav", (np.clip(sust, -1, 1) * 32767).astype(np.int16), SR)
moon = pp.render_plan_v3(build_plan("This is the moon.", style=Style(seed=42)), genome)
sf.write(f"{OUT}/moon.wav", (np.clip(moon, -1, 1) * 32767).astype(np.int16), SR)
gate_off = pp.render_plan_v3(build_plan("This is the moon.", style=Style(seed=42)), genome,
                            overrides={"vowel_gate": False})
sf.write(f"{OUT}/moon_gate_off.wav", (np.clip(gate_off, -1, 1) * 32767).astype(np.int16), SR)

CASES = {
    "sustained /u/, 1.5 s (no segments)": f"{OUT}/sustained_u.wav",
    "'This is the moon.'(gate on)": f"{OUT}/moon.wav",
    "'This is the moon.'(gate off)": f"{OUT}/moon_gate_off.wav",
    "azelma control": "/mnt/data/azelma_line.wav",
    "human woman 'heed'": "/mnt/data/hillenbrand/audio/w01iy.wav",
}
print(f"{'clip':<40} {'p10':>7} {'p90':>7} {'spread':>7} {'mod4-10':>8} {'mod10-20':>9}")
for label, path in CASES.items():
    y, sr = sf.read(path)
    m = mods(y, sr)
    print(f"{label:<40} {m['p10']:7.1f} {m['p90']:7.1f} {m['spread_db']:7.1f} "
          f"{m['mod_4_10']:8.3f} {m['mod_10_20']:9.3f}")
