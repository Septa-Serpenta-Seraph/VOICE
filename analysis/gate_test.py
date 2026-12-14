#!/usr/bin/env python3
"""Does leaving the voice running through consonants make it speech?

Real speech does not switch the voice off at every consonant. Render the sentence both ways,
measure valley depth (intonation-proof), transcribe both, and write both to the audition shelf
for Adora's ear.
"""
import os
import sys

import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402
from valley_depth import valley_depth  # noqa: E402

LINE = "the moon is up and I am here with you"
OUT = "/mnt/data/nar-gate"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))

renders = {}
for tag, ov in (("gate_on", None), ("gate_off", {"vowel_gate": False})):
    out = pp.render_plan_v3(build_plan(LINE, style=Style(seed=42)), genome, overrides=ov)
    sf.write(f"{OUT}/{tag}.wav", (np.clip(out, -1, 1) * 32767).astype(np.int16), SR)
    renders[tag] = out

from faster_whisper import WhisperModel  # noqa: E402

print(f"expected: {LINE!r}\n")
print(f"{'render':<10} {'rms':>7} {'model':<6} heard")
for tag, y in renders.items():
    for m in ("base", "small"):
        model = WhisperModel(m, device="cpu", compute_type="int8")
        segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
        heard = " ".join(s.text for s in segs).strip()
        rms = float(np.sqrt(np.mean(y ** 2)))
        print(f"{tag:<10} {rms:7.4f} {m:<6} {heard!r}")

print("\nvalley depth on vowel midpoints (intonation-proof):")
for tag in renders:
    y = renders[tag]
    vals = []
    for tmid in (0.157, 0.418, 0.680, 0.935, 1.171, 1.642, 2.047, 2.372, 2.686):
        seg = y[int((tmid - 0.02) * SR):int((tmid + 0.02) * SR)]
        d, _f0, _n = valley_depth(seg, SR)
        if d is not None:
            vals.append(d)
    print(f"   {tag:<10} mean {np.mean(vals):5.1f} dB  (human reference 4.7-7.8 dB)")

import subprocess  # noqa: E402
for tag in renders:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/{tag}.wav", "-c:a", "libmp3lame",
                    "-q:a", "4",
                    f"/home/adora/.hermes/artifacts/voice-audition/gate_{tag}.mp3"], check=False)
print("\nmp3s in ~/.hermes/artifacts/voice-audition/gate_*.mp3")
