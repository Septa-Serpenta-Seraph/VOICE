#!/usr/bin/env python3
"""What does the recogniser hear in each version? (my closest thing to an ear here)"""
import os
import sys

import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

LINE = "the moon is up and I am here with you"
WORDS = {"heed": "heed", "hid": "hid", "head": "head", "had": "had",
         "hod": "hod", "hud": "hud", "hood": "hood", "whod": "who'd"}
DIRS = {"base": "/mnt/data/nar-recal4/base", "recal": "/mnt/data/nar-recal4/recal"}

model = WhisperModel("base", device="cpu", compute_type="int8")


def hear(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
    return " ".join(s.text for s in segs).strip().lower()


print("=== the sentence ===")
print(f"expected: {LINE!r}")
for tag, d in DIRS.items():
    heard = hear(os.path.join(d, "line.wav"))
    exp = set(LINE.split())
    got = set(heard.replace(".", "").replace(",", "").split())
    print(f"  {tag:<6} heard: {heard!r}")
    print(f"         words matched {len(exp & got)}/{len(exp)}")

print("\n=== the eight carriers, heard one at a time ===")
print(f"{'word':<7} {'base':<22} {'recal':<22}")
hits = {"base": 0, "recal": 0}
for w, spoken in WORDS.items():
    cells = []
    for tag, d in DIRS.items():
        p = os.path.join(d, f"hvd_{w}.wav")
        h = hear(p) if os.path.exists(p) else "(missing)"
        ok = h.strip(" .!?") == spoken.strip(" .!?")
        hits[tag] += ok
        cells.append(f"{h[:20]:<20}{'✓' if ok else ' '}")
    print(f"{w:<7} {cells[0]:<22} {cells[1]:<22}")
print(f"\nrecognised exactly: base {hits['base']}/8   recal {hits['recal']}/8")
