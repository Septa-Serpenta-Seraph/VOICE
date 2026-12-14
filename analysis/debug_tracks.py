#!/usr/bin/env python3
"""Where does F2 go between the plan and the audio?

Builds the formant tracks exactly the way render_plan_v3 does, applies the transition pass,
and prints F1/F2/F3 through the vowel so the loss can be located (track vs synth).
"""
import os
import sys

import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from render_plan import Style, build_plan  # noqa: E402
from time_varying import apply_transitions  # noqa: E402
import prosody_poststage as pp  # noqa: E402

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
SR = pp.SR
plan = build_plan("heed", style=Style(seed=42))
vowel = [s for s in plan.segments if s.kind == "vowel"][0]
print(f"plan vowel segment: {vowel.t0:.3f}-{vowel.t1:.3f}s  targets={vowel.targets}")

n_total = int(plan.segments[-1].t1 * SR) + 2400
tracks = {f"F{i}": np.zeros(n_total) for i in range(1, 5)}
default_formants = {"F1": 450, "F2": 1500, "F3": 2770, "F4": 3100}
default_bw = {"F1": 80, "F2": 100, "F3": 120, "F4": 150}
for seg in plan.segments:
    if seg.kind == "silence" or seg.kind in pp.CONSONANT_KINDS:
        continue
    t0, t1 = int(seg.t0 * SR), min(int(seg.t1 * SR), n_total)
    if t0 >= t1:
        continue
    targets = dict(seg.targets) if seg.targets else default_formants
    for f in ["F1", "F2", "F3", "F4"]:
        tracks[f][t0:t1] = targets.get(f, default_formants[f])

print("\nbefore transitions, F2 at the vowel midpoint: "
      f"{tracks['F2'][int((vowel.t0 + vowel.t1) / 2 * SR)]:.0f}")
print("before transitions, zero-filled samples:",
      {k: int(np.sum(v == 0)) for k, v in tracks.items()})

tracks2 = apply_transitions(plan, genome, {k: v.copy() for k, v in tracks.items()})

print("\n  t(s)    F1     F2     F3      region")
for frac in [0.0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0]:
    t = vowel.t0 + frac * (vowel.t1 - vowel.t0)
    i = min(int(t * SR), n_total - 1)
    print(f"  {t:5.3f}  {tracks2['F1'][i]:5.0f}  {tracks2['F2'][i]:5.0f}  {tracks2['F3'][i]:5.0f}"
          f"      {'vowel' if frac in (0.15, 0.3, 0.45, 0.6, 0.75) else 'edge'}")

# what a pure, transition-free vowel would give, for contrast
print(f"\nvowel target: F1 {vowel.targets.get('F1')}  F2 {vowel.targets.get('F2')}  "
      f"F3 {vowel.targets.get('F3')}")
