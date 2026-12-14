#!/usr/bin/env python3
"""Vowel probe with a working oracle: which hVd words does the synth say recognizably?

Human baseline through this same recogniser on the same words: 34% (130/384, Hillenbrand women).
Runs the eight carriers under the current (measured-median) grid and under the shipped grid, so
today's recalibration gets graded by recognition, not by formant bands.
"""
import os
import subprocess
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

WORDS = {"heed": "heed", "hid": "hid", "head": "head", "had": "had",
         "hod": "hod", "hud": "hud", "hood": "hood", "whod": "who'd"}
OUT = "/mnt/data/carrier_probe"
os.makedirs(OUT, exist_ok=True)


def clean(s):
    return s.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "").strip()


def probe(tag):
    genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
    model = WhisperModel("base", device="cpu", compute_type="int8")
    hits = 0
    lines = []
    for w, spoken in WORDS.items():
        a = pp.render_plan_v3(build_plan(w, style=Style(seed=42)), genome)
        y = librosa.resample(a.astype(np.float64), orig_sr=SR, target_sr=16000)
        segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
        heard = clean(" ".join(s.text for s in segs))
        ok = heard.strip("'") == spoken
        hits += ok
        lines.append(f"    {w:<6} -> {heard!r:<14} {'HIT' if ok else ''}")
    print(f"  {tag}: {hits}/{len(WORDS)} recognized  (human baseline 34%)")
    for l in lines:
        print(l)
    return hits


print("=== vowel probe, working oracle ===")
print("\nmeasured-median grid (current):")
recal = probe("measured-median")
subprocess.run([sys.executable, os.path.join(HERE, "grid_patch.py"), "restore"], check=True,
               capture_output=True)
print("\nshipped grid:")
base = probe("shipped")
subprocess.run([sys.executable, os.path.join(HERE, "grid_patch.py"), "apply"], check=True,
               capture_output=True)
print(f"\nresult: measured-median {recal}/8 vs shipped {base}/8; "
      f"grid left as measured-median.")
