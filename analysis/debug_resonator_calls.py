#!/usr/bin/env python3
"""What formant frequencies does the plan-path synth actually ask the resonator for?

The track says F2 2350 through the vowel; the resonator reproduces 2350 in isolation; the
rendered audio has no peak there. So log every (freq, bw) the synthesis loop requests.
"""
import collections
import os
import sys

import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan  # noqa: E402

calls = collections.Counter()


def logging_coeffs(freq, bw, sr):
    calls[(round(freq / 50) * 50, round(bw / 10) * 10)] += 1
    return real_coeffs(freq, bw, sr)


real_coeffs = pp._resonator_coeffs
pp._resonator_coeffs = logging_coeffs

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
a = pp.render_plan_v3(build_plan("heed", style=Style(seed=42)), genome)
print(f"rendered {len(a)} samples ({len(a)/pp.SR:.3f} s)\n")
print("resonator requests (freq Hz, bw Hz) -> frames:")
for (f, bw), n in sorted(calls.items()):
    print(f"   {f:>6} Hz  bw {bw:>5}  x{n}")
n_hi = sum(n for (f, _), n in calls.items() if f > 2000)
print(f"\nrequests above 2 kHz: {n_hi} of {sum(calls.values())}")
