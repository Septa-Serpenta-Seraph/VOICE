#!/usr/bin/env python3
"""Listen with the ears I actually have.

I cannot hear timbre. What I can do: transcribe both versions with the same recogniser, compare
each carrier's formants to the 48-women band, and hunt for artifacts (clipping, DC, dropouts,
silences, tilt) that would make either version worse in a call. Everything below is measurement,
never a claim about how it sounds.
"""
import glob
import os
import sys

import librosa
import numpy as np
import soundfile as sf

sys.path.insert(0, "/home/adora/.hermes/scripts")
from tracker_v5_final import CFG, WORDS, track  # noqa: E402

LINE_TEXT = "the moon is up and I am here with you"
BASE = "/mnt/data/nar-recal4/base"
RECAL = "/mnt/data/nar-recal4/recal"


def facts(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    peak = float(np.max(np.abs(y)))
    rms = float(np.sqrt(np.mean(y ** 2)))
    clipped = float(np.mean(np.abs(y) >= 0.999))
    dc = float(np.mean(y))
    fr = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
    sil = float(np.mean(fr < (fr.max() * 0.02)))
    f0 = librosa.yin(y, fmin=70, fmax=400, sr=sr)
    f0 = f0[np.isfinite(f0)]
    return {
        "dur": len(y) / sr, "sr": sr, "peak": peak, "rms": rms, "clipped%": 100 * clipped,
        "dc": dc, "silent%": 100 * sil, "f0_med": float(np.median(f0)) if len(f0) else float("nan"),
    }


print("=== artifact / register check ===")
print(f"{'file':<26} {'dur':>6} {'sr':>7} {'peak':>6} {'rms':>7} {'clip%':>6} {'dc':>8} "
      f"{'silent%':>8} {'F0':>6}")
for label, p in (("base line", f"{BASE}/line.wav"), ("recal line", f"{RECAL}/line.wav")):
    f = facts(p)
    print(f"{label:<26} {f['dur']:6.2f} {f['sr']:>7} {f['peak']:6.3f} {f['rms']:7.4f} "
          f"{f['clipped%']:6.2f} {f['dc']:+8.5f} {f['silent%']:8.1f} {f['f0_med']:6.1f}")

print("\n=== per-carrier formants: base vs recal vs the 48 women ===")
bands = {}
import csv  # noqa: E402
for r in csv.DictReader(open("/home/adora/narusya-voice/data/hillenbrand_bands_v5.csv")):
    if r["group"] == "women":
        bands[r["word"]] = ((float(r["F1_p10"]), float(r["F1_p90"])),
                            (float(r["F2_p10"]), float(r["F2_p90"])),
                            (float(r["F3_p10"]), float(r["F3_p90"])))
print(f"{'word':<7} {'base F1/F2':>14} {'in?':>9}   {'recal F1/F2':>14} {'in?':>9}")
ins = {"base": 0, "recal": 0}
tot = 0
for w in ["heed", "hid", "head", "had", "hod", "hud", "hood", "whod"]:
    vid = next(k for k, v in WORDS.items() if v == w)
    row = {}
    for tag, d in (("base", BASE), ("recal", RECAL)):
        p = f"{d}/hvd_{w}.wav"
        got = track(p, *CFG[vid]) if os.path.exists(p) else None
        row[tag] = got
    b = bands[w]
    cells = []
    for tag in ("base", "recal"):
        got = row[tag]
        if got is None:
            cells.append(("unmeasurable", 0, 2))
            continue
        n_in = sum(1 for i in range(2) if b[i][0] <= got[i] <= b[i][1])
        ins[tag] += n_in
        cells.append((f"{got[0]:.0f}/{got[1]:.0f}", n_in, 2))
    tot += 2
    print(f"{w:<7} {cells[0][0]:>14} {cells[0][1]}/{cells[0][2]:<7}   "
          f"{cells[1][0]:>14} {cells[1][1]}/{cells[1][2]:<7}")
print(f"\nF1+F2 in band: base {ins['base']}/{tot}, recal {ins['recal']}/{tot}")
