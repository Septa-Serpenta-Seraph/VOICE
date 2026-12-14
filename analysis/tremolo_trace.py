#!/usr/bin/env python3
"""Where is the 4.4 Hz shudder born? Track it through the stages.

Plan-path sustained /u/ carries a 4.4 / 8.9 / 13.3 Hz amplitude tremolo (spread 3.5 dB)
that phase1's continuous render does not (spread 0.34 dB). Not oversampling, not sub-bass.
So: capture the per-frame SOURCE, then filter it myself with the same coefficients, and compare
envelope modulation at each stage.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml
from scipy.signal import lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
import time_varying as tv  # noqa: E402
from frame_renderer import resonator_coeffs  # noqa: E402
from render_plan import RenderPlan, Segment, Style, SR  # noqa: E402

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
DUR = 1.5


def mods(y, sr, label, win_ms=50, hop_ms=5):
    if sr != 16000:
        y = librosa.resample(np.asarray(y, dtype=np.float64), orig_sr=sr, target_sr=16000)
    y = y / (np.max(np.abs(y)) + 1e-12)
    win, hop = int(win_ms * 16), int(hop_ms * 16)
    n = 1 + (len(y) - win) // hop
    env = np.array([np.sqrt(np.mean(y[i * hop:i * hop + win] ** 2)) for i in range(n)])
    db = 20 * np.log10(env + 1e-9)
    rel = db - np.median(db)
    spec = np.abs(np.fft.rfft(rel - rel.mean()))
    fq = np.fft.rfftfreq(len(rel), hop_ms / 1000)
    b = lambda lo, hi: float(np.sum(spec[(fq >= lo) & (fq < hi)] ** 2))
    tot = b(0.5, 25) + 1e-12
    m = (fq >= 2) & (fq < 20)
    top = sorted(round(float(f), 1) for f in fq[m][np.argsort(spec[m])[::-1][:3]])
    print(f"{label:<38} mod4-10 {b(4,10)/tot:.3f}  mod10-20 {b(10,20)/tot:.3f}  "
          f"spread {np.percentile(db,90)-np.percentile(db,10):5.2f} dB  peaks {top}")


# capture the per-frame source exactly as the renderer builds it
recorded = []
real = tv._lf_source_frame


def spy(f0, rd, n, state, sr, jit, rng):
    out, st = real(f0, rd, n, state, sr, jit, rng)
    recorded.append(np.array(out))
    fps = getattr(spy, "f0s", [])
    fps.append(round(float(f0), 2))
    spy.f0s = fps
    return out, st


tv._lf_source_frame = spy
plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
plan.segments = [Segment(i=0, phone="u", kind="vowel", t0=0.0, t1=DUR, word=0, syll=0, stress=1,
                         voiced=True, targets={"F1": 454, "F2": 1095, "F3": 2670, "F4": 3100})]
render = pp.render_plan_v3(plan, genome)
tv._lf_source_frame = real

src = np.concatenate(recorded)[: len(render)]
print(f"captured {len(recorded)} frames of source; f0 per frame min {min(spy.f0s):.1f} "
      f"max {max(spy.f0s):.1f}")
mods(src, SR, "1. per-frame SOURCE (before filtering)")
# single-shot filter with the same coefficients + radiation, my own replication
out = np.zeros_like(src)
for name, f in (("F1", 454.0), ("F2", 1095.0), ("F3", 2670.0), ("F4", 3100.0)):
    bw = {"F1": 80.0, "F2": 100.0, "F3": 120.0, "F4": 150.0}[name]
    b, a = resonator_coeffs(f, bw, SR)
    out += lfilter(b, a, src)
mods(out, SR, "2. source -> single-shot bank (mine)")
mods(np.diff(out, prepend=out[0]), SR, "3. single-shot + radiation")
mods(render, SR, "4. real plan-path render")
mods(librosa.resample(render, orig_sr=SR, target_sr=16000), 16000, "5. real render (sanity, same)")
sf.write("/mnt/data/nar-texture/source.wav", (np.clip(src, -1, 1) * 32767).astype(np.int16), SR)
print("\nsource written to /mnt/data/nar-texture/source.wav")
