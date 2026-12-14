#!/usr/bin/env python3
"""Verify the aperiodicity fix: render with genome-driven targets and listen again."""
import os
import sys

import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402

OUT = "/mnt/data/nar-fixed"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
LINE = "the moon is up and I am here with you"
WORDS = ["heed", "hid", "head", "had", "hod", "hud", "hood", "whod"]

for w in WORDS + [LINE]:
    a = pp.render_plan_v3(build_plan(w, style=Style(seed=42)), genome)
    name = "line" if w == LINE else f"hvd_{w}"
    sf.write(f"{OUT}/{name}.wav", (np.clip(a, -1, 1) * 32767).astype(np.int16), SR)
print(f"rendered into {OUT}")


def dips(a, thresh_db=12.0):
    env = np.abs(a)
    win = int(0.005 * SR)
    env = np.convolve(env, np.ones(win) / win, mode="same")
    db = 20 * np.log10(env + 1e-9)
    peak = db.max()
    n = i = 0
    while i < len(db):
        if db[i] < peak - thresh_db:
            n += 1
            while i < len(db) and db[i] < peak - thresh_db:
                i += 1
        else:
            i += 1
    return n


from faster_whisper import WhisperModel  # noqa: E402

print(f"\nexpected line: {LINE!r}\n")
print(f"{'variant':<18} {'model':<6} {'rms':>7} {'dips':>6}  heard")
for tag, p in (("before (recal)", "/mnt/data/nar-recal4/recal/line.wav"),
               ("after (fixed)", f"{OUT}/line.wav")):
    y, sr = sf.read(p)
    for model_name in ("base", "small"):
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
        heard = " ".join(s.text for s in segs).strip()
        print(f"{tag:<18} {model_name:<6} {float(np.sqrt(np.mean(y**2))):7.4f} {dips(y):>6}  {heard!r}")

print("\ncarriers (base model):")
model = WhisperModel("base", device="cpu", compute_type="int8")
for tag, d in (("before", "/mnt/data/nar-recal4/recal"), ("after", OUT)):
    hits = []
    for w in WORDS:
        p = os.path.join(d, f"hvd_{w}.wav")
        if not os.path.exists(p):
            continue
        y, _ = sf.read(p)
        segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
        hits.append(f"{w}->{(' '.join(s.text for s in segs).strip() or '∅')}")
    print(f"  {tag:<7} " + "  ".join(hits))
