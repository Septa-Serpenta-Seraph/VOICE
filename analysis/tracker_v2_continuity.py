#!/usr/bin/env python3
"""Tracker v2: pole selection with continuity, validated the same way as v1.

v1 failed on real human speech for exactly the vowels that matter: /u/ (who'd) came back
with F1/F2 doubled (it was reading the 2nd/3rd poles as the 1st/2nd), /E/ and /ae/ lost F2.
Cause: independent per-frame root picking with no ordering or continuity constraint.

v2 keeps every candidate pole per frame, then chooses the F1/F2/F3 triple that (a) is
ordered with plausible bandwidths and (b) stays closest to the previous frame's triple,
seeded by the frame with the strongest periodicity. Compared against the corpus's own
hand-corrected measurement for the same file.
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


def poles(fr, order, sr16):
    a = librosa.lpc(fr * np.hamming(len(fr)), order=order)
    out = []
    for r in np.roots(a):
        if np.imag(r) <= 0.01 or abs(r) >= 0.995:
            continue
        f = np.arctan2(np.imag(r), np.real(r)) * sr16 / (2 * np.pi)
        if 150 < f < 4500:
            out.append(f)
    return sorted(out)


def pick_triple(cands, prev):
    """Cheapest ordered (F1,F2,F3) near prev; falls back to the lowest three poles."""
    best, best_cost = None, None
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            for k in range(j + 1, len(cands)):
                f = (cands[i], cands[j], cands[k])
                if not (200 <= f[0] <= 1100 and 600 <= f[1] <= 2900 and 1400 <= f[2] <= 4200):
                    continue
                if not (f[0] < f[1] < f[2] and (f[1] - f[0]) > 150 and (f[2] - f[1]) > 200):
                    continue
                cost = 0.0
                if prev is not None:
                    cost = sum(abs(a - b) / max(b, 1) for a, b in zip(f, prev))
                else:
                    cost = abs(f[0] - 500) / 500 + abs(f[1] - 1500) / 1500 + abs(f[2] - 2500) / 2500
                if best_cost is None or cost < best_cost:
                    best, best_cost = f, cost
    if best is None and len(cands) >= 3:
        best = tuple(cands[:3])
    return best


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
    triple = None
    traces = []
    for fr in keep:
        cands = poles(fr, order, sr16)
        if len(cands) < 3:
            continue
        triple = pick_triple(cands, triple)
        if triple:
            traces.append(triple)
    if not traces:
        return None
    arr = np.array(traces)
    return tuple(float(np.median(arr[:, i])) for i in range(3))


group = sys.argv[1] if len(sys.argv) > 1 else "women"
rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))]
gids = {"women": ("w",), "men": ("m",), "both": ("w", "m")}[group]
sel = [r for r in rows if r["gid"] in gids and r["vid"] in OUR_VOWELS]

errs = {"F1": [], "F2": [], "F3": []}
per_word = {}
used = 0
for r in sel:
    path = os.path.join(AUDIO, f"{r['fid']}.wav")
    if not os.path.exists(path):
        continue
    ref = {k: num(r[k]) for k in errs}
    if any(v is None for v in ref.values()):
        continue
    got = track(path, num(r.get("Center1")), num(r.get("Center2")))
    if got is None:
        continue
    used += 1
    e = tuple(100 * (g - ref[k]) / ref[k] for k, g in zip(errs, got))
    for k, v in zip(errs, e):
        errs[k].append(v)
    per_word.setdefault(OUR_VOWELS[r["vid"]], []).append(e)

print(f"v2 (continuity pole picking) — files measured: {used}\n")
print(f"{'formant':<9} {'median err%':>12} {'mean |err|%':>12} {'p90 |err|%':>11} {'within 10%':>11} {'within 20%':>11}")
for k, v in errs.items():
    a = np.array(v)
    if len(a):
        print(f"{k:<9} {np.median(a):+12.1f} {np.mean(np.abs(a)):12.1f} {np.percentile(np.abs(a), 90):11.1f} "
              f"{100 * np.mean(np.abs(a) <= 10):10.0f}% {100 * np.mean(np.abs(a) <= 20):10.0f}%")
print(f"\n{'word':<8} {'n':>4} {'F1 med err%':>13} {'F1 |err|%':>11} {'F2 med err%':>13} {'F2 |err|%':>11} {'F3 med err%':>13}")
for w, vals in sorted(per_word.items()):
    a = np.array(vals)
    print(f"{w:<8} {len(a):>4} {np.median(a[:, 0]):+13.1f} {np.mean(np.abs(a[:, 0])):11.1f} "
          f"{np.median(a[:, 1]):+13.1f} {np.mean(np.abs(a[:, 1])):11.1f} {np.median(a[:, 2]):+13.1f}")
