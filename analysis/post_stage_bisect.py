#!/usr/bin/env python3
"""Which post stage costs the ~11 dB? Toggle them one at a time on a sustained vowel."""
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
from render_plan import RenderPlan, Segment, Style  # noqa: E402

SR = pp.SR
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
plan.segments = [Segment(i=0, phone="i", kind="vowel", t0=0.0, t1=0.6, word=0, syll=0,
                         stress=1, voiced=True,
                         targets={"F1": 438, "F2": 2766, "F3": 3420, "F4": 3100})]

real_tilt = pp.apply_fixed_tilt
real_sub = pp.pitch_locked_sub_bass
real_ap = pp.aperiodicity_with_voicing
real_gauss = ndi.gaussian_filter1d
zero_sub = lambda *a, **k: np.zeros(len(a[0])) if a else np.zeros(1)
pass_ap = lambda signal, *a, **k: signal
ident = lambda x, *a, **k: x if not hasattr(a[0], "__len__") else x


def hnr(x):
    x = x[: int(0.6 * SR)]
    x = x / (np.max(np.abs(x)) + 1e-12)
    h = librosa.effects.harmonic(x, margin=3.0)
    r = x - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return 10 * np.log10(eh / er) if er > 0 else float("inf")


variants = {
    "as_is": (real_tilt, real_sub, real_ap, real_gauss),
    "no_tilt": (ident, real_sub, real_ap, real_gauss),
    "no_sub_bass": (real_tilt, zero_sub, real_ap, real_gauss),
    "no_aperiodicity": (real_tilt, real_sub, pass_ap, real_gauss),
    "no_gaussian_masks": (real_tilt, real_sub, real_ap, None),
    "no_post_at_all": (ident, zero_sub, pass_ap, real_gauss),
}
print(f"{'variant':<20} {'rms':>7} {'HNR dB':>8}  peak")
for tag, (tilt, sub, ap, gauss) in variants.items():
    pp.apply_fixed_tilt = tilt
    pp.pitch_locked_sub_bass = sub
    pp.aperiodicity_with_voicing = ap
    if gauss is None:
        ndi.gaussian_filter1d = lambda x, sigma=1, *a, **k: x
    else:
        ndi.gaussian_filter1d = real_gauss
    out = pp.render_plan_v3(plan, genome)
    print(f"{tag:<20} {float(np.sqrt(np.mean(out**2))):7.4f} {hnr(out):8.1f}  "
          f"{float(np.max(np.abs(out))):.3f}")
pp.apply_fixed_tilt = real_tilt
pp.pitch_locked_sub_bass = real_sub
pp.aperiodicity_with_voicing = real_ap
ndi.gaussian_filter1d = real_gauss
print("\nreference: the same vowel through the plan's filter stage alone measured 19.6 dB")
