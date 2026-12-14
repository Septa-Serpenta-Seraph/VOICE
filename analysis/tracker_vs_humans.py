#!/usr/bin/env python3
"""Track the tracker against humans.

Runs our LPC-14 steady-state formant tracker over the REAL Hillenbrand recordings and
compares each measurement to the corpus's own hand-corrected value for the same file.
This is the validation the project was missing: instrument vs published measurement,
same audio, human speech.

Usage: tracker_vs_humans.py [women|men|both] [max_files]
"""
import csv
import os
import sys

import librosa
import numpy as np
import soundfile as sf

CSV = "/mnt/data/hillenbrand/vowdata.csv"
AUDIO = "/mnt/data/hillenbrand/audio"
OUR_VOWELS = {"iy": "heed", "ih": "hid", "eh": "head", "ae": "had",
              "ah": "hod", "uh": "hud", "oo": "hood", "uw": "whod"}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def track(path, t_start_ms=None, t_end_ms=None, order=14, sr16=16000):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=sr16)
    y = y / (np.max(np.abs(y)) + 1e-12)
    if t_start_ms is not None and t_end_ms is not None and t_end_ms > t_start_ms:
        a, b = int(t_start_ms / 1000 * sr16), int(t_end_ms / 1000 * sr16)
        a, b = max(0, a), min(len(y), b)
        if b - a > 800:
            y = y[a:b]
    win, hop = 400, 80
    frames = librosa.util.frame(y, frame_length=win, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    keep = frames[rms > max(rms.max() * 0.5, 0.02)]
    f1s, f2s, f3s = [], [], []
    for fr in keep:
        a = librosa.lpc(fr * np.hamming(win), order=order)
        rts = [r for r in np.roots(a) if np.imag(r) > 0.01 and abs(r) < 0.995]
        frq = sorted(np.arctan2(np.imag(r), np.real(r)) * sr16 / (2 * np.pi) for r in rts)
        frq = [f for f in frq if 200 < f < 4500]
        if len(frq) >= 3:
            f1s.append(frq[0]); f2s.append(frq[1]); f3s.append(frq[2])
    if not f1s:
        return None
    return float(np.median(f1s)), float(np.median(f2s)), float(np.median(f3s))


group = sys.argv[1] if len(sys.argv) > 1 else "women"
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10_000

rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))]
gids = {"women": ("w",), "men": ("m",), "both": ("w", "m")}[group]
sel = [r for r in rows if r["gid"] in gids and r["vid"] in OUR_VOWELS]
print(f"corpus rows for {group}: {len(sel)}")

errs = {"F1": [], "F2": [], "F3": []}
per_word = {}
used = 0
for r in sel[:limit]:
    fid = r["fid"]
    path = os.path.join(AUDIO, f"{fid}.wav")
    if not os.path.exists(path):
        continue
    ref = {k: num(r[k]) for k in errs}
    if any(v is None for v in ref.values()):
        continue
    c1, c2 = num(r.get("Center1")), num(r.get("Center2"))
    got = track(path, c1, c2)
    if got is None:
        continue
    used += 1
    for k, g in zip(errs, got):
        if ref[k]:
            errs[k].append(100 * (g - ref[k]) / ref[k])
    per_word.setdefault(OUR_VOWELS[r["vid"]], []).append(
        tuple(100 * (g - ref[k]) / ref[k] for k, g in zip(errs, got)))

print(f"files measured: {used}\n")
print(f"{'formant':<9} {'median err%':>12} {'mean |err|%':>12} {'p90 |err|%':>11} {'within 10%':>11} {'within 20%':>11}")
for k, v in errs.items():
    a = np.array(v)
    if not len(a):
        continue
    print(f"{k:<9} {np.median(a):+12.1f} {np.mean(np.abs(a)):12.1f} {np.percentile(np.abs(a), 90):11.1f} "
          f"{100 * np.mean(np.abs(a) <= 10):10.0f}% {100 * np.mean(np.abs(a) <= 20):10.0f}%")

print(f"\n{'word':<8} {'n':>4}  {'F1 median err%':>15} {'F2 median err%':>15} {'F3 median err%':>15}")
for w, vals in sorted(per_word.items()):
    a = np.array(vals)
    print(f"{w:<8} {len(a):>4}  {np.median(a[:, 0]):+15.1f} {np.median(a[:, 1]):+15.1f} {np.median(a[:, 2]):+15.1f}")
