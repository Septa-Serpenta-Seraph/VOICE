#!/usr/bin/env python3
"""Find what is eating the speech.

Adora's ear: "like someone rapidly putting their hand over their mouth and removing it while
making an aaaahhhh sound. Not speech." That is an amplitude envelope being chopped, plus a
uniform vowel. So: (1) measure the envelope for fast dips, (2) list the plan's micro_dips,
(3) render the same sentence with the post-stage layers removed one at a time and ask the
recogniser after each. Layered subtraction, not theory.
"""
import os
import sys

import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan  # noqa: E402

LINE = "the moon is up and I am here with you"
OUT = "/mnt/data/nar-variants"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = build_plan(LINE, style=Style(seed=42))

# 1. events
kinds = {}
for e in plan.events:
    kinds.setdefault(e.kind, []).append(round(e.t, 3))
print("plan events on the sentence:")
for k, v in kinds.items():
    print(f"   {k:<12} x{len(v)}  at {v[:8]}{' …' if len(v) > 8 else ''}")

# 2. envelope of the current render
p = f"{OUT}/as_is.wav"
a = pp.render_plan_v3(plan, genome)
sf.write(p, (np.clip(a, -1, 1) * 32767).astype(np.int16), pp.SR)
env = np.abs(a)
win = int(0.005 * pp.SR)
env = np.convolve(env, np.ones(win) / win, mode="same")
db = 20 * np.log10(env + 1e-9)
peak = db.max()
dips = []
i = 0
while i < len(db):
    if db[i] < peak - 12:
        j = i
        while j < len(db) and db[j] < peak - 12:
            j += 1
        dips.append(((j - i) / pp.SR, i / pp.SR))
        i = j
    else:
        i += 1
print(f"\nenvelope: {len(dips)} sustained dips >12 dB below peak in a {len(a)/pp.SR:.2f} s line")
print("   dip durations (s):", [round(d, 3) for d, _ in dips[:12]])
if len(dips) > 1:
    gaps = [round(dips[k + 1][1] - dips[k][1], 3) for k in range(min(len(dips) - 1, 8))]
    print("   gap between dips (s):", gaps)

# 3. layered subtraction
real_ap = pp.aperiodicity_with_voicing


def passthrough(signal, voicing_mask, sr, targets=None, seed=42):
    return signal


variants = {
    "as_is": (genome, None),
    "no_sub_bass": (genome, {"effect_scale": {"sub_bass": 0.0}}),
    "no_aperiodicity": (genome, None),
    "no_ap_no_sub": (genome, {"effect_scale": {"sub_bass": 0.0}}),
}
for tag, (g, ov) in variants.items():
    if tag.startswith("no_ap"):
        pp.aperiodicity_with_voicing = passthrough
    else:
        pp.aperiodicity_with_voicing = real_ap
    out = pp.render_plan_v3(plan, g, overrides=ov)
    sf.write(f"{OUT}/{tag}.wav", (np.clip(out, -1, 1) * 32767).astype(np.int16), pp.SR)
pp.aperiodicity_with_voicing = real_ap

from faster_whisper import WhisperModel  # noqa: E402
model = WhisperModel("base", device="cpu", compute_type="int8")
print(f"\nexpected: {LINE!r}\n")
for tag in variants:
    y, sr = sf.read(f"{OUT}/{tag}.wav")
    segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
    heard = " ".join(s.text for s in segs).strip()
    rms = float(np.sqrt(np.mean(y ** 2)))
    print(f"   {tag:<18} rms {rms:.4f}  heard: {heard!r}")
print(f"\nvariants written to {OUT}/")
