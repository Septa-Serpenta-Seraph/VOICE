#!/usr/bin/env python3
"""Instrument the real path: what f0 and what resonator values does each frame actually get?"""
import os
import sys

import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
import time_varying as tv  # noqa: E402
from render_plan import RenderPlan, Segment, Style  # noqa: E402

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
plan.segments = [Segment(i=0, phone="i", kind="vowel", t0=0.0, t1=0.6, word=0, syll=0,
                         stress=1, voiced=True,
                         targets={"F1": 438, "F2": 2766, "F3": 3420, "F4": 3100})]

f0_log = []
coeff_log = []
src_log = []

real_src = pp._lf_source_frame
real_co = pp._resonator_coeffs


def src_wrap(f0, rd, n, state, sr, jit, rng):
    out, st = real_src(f0, rd, n, state, sr, jit, rng)
    f0_log.append(round(float(f0), 2))
    src_log.append(np.array(out))
    return out, st


def co_wrap(f, bw, sr):
    coeff_log.append((round(float(f), 1), round(float(bw), 1)))
    return real_co(f, bw, sr)


tv._lf_source_frame = src_wrap
pp._lf_source_frame = src_wrap
pp._resonator_coeffs = co_wrap
out = pp.render_plan_v3(plan, genome)
tv._lf_source_frame = real_src
pp._lf_source_frame = real_src
pp._resonator_coeffs = real_co

print(f"rendered {len(out)} samples ({len(out)/pp.SR:.3f} s), {len(f0_log)} frames of 240")
print(f"\nf0 per frame (first 20): {f0_log[:20]}")
print(f"f0 min/max/std: {min(f0_log):.2f} / {max(f0_log):.2f} / {np.std(f0_log):.2f}")
d = np.diff(f0_log)
print(f"frame-to-frame f0 step: mean |{np.mean(np.abs(d)):.3f}| Hz, max {np.max(np.abs(d)):.3f} Hz")

print(f"\nresonator (f, bw) calls: {len(coeff_log)} for {len(f0_log)} frames "
      f"= {len(coeff_log)/max(1,len(f0_log)):.1f} bands/frame")
uniq = {}
for f, bw in coeff_log:
    uniq.setdefault((f, bw), 0)
    uniq[(f, bw)] += 1
print("distinct (f, bw) pairs, most common:")
for (f, bw), c in sorted(uniq.items(), key=lambda kv: -kv[1])[:10]:
    print(f"   F {f:7.1f}  Bw {bw:6.1f}   x{c}")

# source continuity: concat the recorded frames exactly as the renderer does
whole = np.concatenate(src_log)[:len(out)]


def hnr(x):
    import librosa
    x = x / (np.max(np.abs(x)) + 1e-12)
    h = librosa.effects.harmonic(x, margin=3.0)
    r = x - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return 10 * np.log10(eh / er) if er > 0 else float("inf")


print(f"\nrecorded source: HNR {hnr(whole[:len(out)]):.1f} dB, "
      f"rms {float(np.sqrt(np.mean(whole**2))):.4f}  (my clean replication: 19.1 dB)")
print(f"render output:   HNR {hnr(out):.1f} dB")
