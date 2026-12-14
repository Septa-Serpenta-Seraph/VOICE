#!/usr/bin/env python3
"""Is the excess vowel noise from the per-frame rendering?

Vowels in the rendered sentence sit at HNR 10.6 dB; the genome's own target is 19.1 dB (and the
human reference is 11.9). So there is roughly 8 dB of noise that should not be there.

Test: the SAME vowel rendered two ways.
  a) phase1_synth.render_vowel  — one continuous LF source through the formant bank
  b) render_plan_v3             — a plan whose vowel is a long segment (per-frame source path)
If (b) is noisier than (a), the noise comes from how the plan path builds the source frame by
frame, not from the vowel or the filter.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import phase1_synth as p1  # noqa: E402
import prosody_poststage as pp  # noqa: E402
from render_plan import Segment, RenderPlan, Style, build_plan, SR  # noqa: E402

SR16 = 16000
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
OUT = "/mnt/data/nar-noise-test"
os.makedirs(OUT, exist_ok=True)


def hnr(x, sr=SR16):
    h = librosa.effects.harmonic(x, margin=3.0)
    r = x - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return 10 * np.log10(eh / er) if er > 0 else float("inf")


rc = {}
# (a) continuous
sig = p1.render_vowel(genome, "i", 190.0, 1.0, "lf", np.random.default_rng(42))
sf.write(f"{OUT}/a_continuous_i.wav", (np.clip(sig, -1, 1) * 32767).astype(np.int16), SR)
rc["a_continuous_i"] = sig

# (b) plan path, one long vowel segment (no consonants around it)
plan = RenderPlan(style=Style(seed=42), segments=[], events=[])
plan.segments = [Segment(i=0, phone="i", kind="vowel", t0=0.0, t1=1.0, word=0, syll=0,
                         stress=1, voiced=True,
                         targets={"F1": 438, "F2": 2766, "F3": 3420, "F4": 3100})]
sig2 = pp.render_plan_v3(plan, genome)
sf.write(f"{OUT}/b_plan_i.wav", (np.clip(sig2, -1, 1) * 32767).astype(np.int16), SR)
rc["b_plan_i"] = sig2

# (c) plan path, the real hVd word (consonants around the vowel)
sig3 = pp.render_plan_v3(build_plan("heed", style=Style(seed=42)), genome)
sf.write(f"{OUT}/c_heed.wav", (np.clip(sig3, -1, 1) * 32767).astype(np.int16), SR)
rc["c_heed"] = sig3

print(f"{'render':<18} {'dur s':>6} {'rms':>7} {'HNR dB':>8} {'flatness':>9}  verdict")
for k, x in rc.items():
    y = librosa.resample(x.astype(np.float64), orig_sr=SR, target_sr=SR16)
    y = y / (np.max(np.abs(y)) + 1e-12)
    mid = y[len(y) // 4:3 * len(y) // 4]
    print(f"{k:<18} {len(x)/SR:6.2f} {float(np.sqrt(np.mean(x**2))):7.4f} {hnr(mid):8.1f} "
          f"{float(np.mean(librosa.feature.spectral_flatness(y=mid))):9.4f}")
print("\ngenome's designed HNR target: 19.1 dB; human reference recordings: 11.9 dB")
