#!/usr/bin/env python3
"""Focus: /u/ (who'd) is the one vowel v3 still gets wrong.

Sweep the bandwidth ceiling and LPC order over just the women's /uw/ files, scored against
the corpus's own measurement for the same file. Goal: find a configuration where the
merged F1/F2 pair of a high back rounded vowel separates correctly.
"""
import csv
import os

import librosa
import numpy as np
import soundfile as sf

CSV = "/mnt/data/hillenbrand/vowdata.csv"
AUDIO = "/mnt/data/hillenbrand/audio"
SR16 = 16000
VID = "uw"


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def poles(fr, order, bw_lo, bw_hi):
    a = librosa.lpc(fr * np.hamming(len(fr)), order=order)
    out = []
    for r in np.roots(a):
        if np.imag(r) <= 0.0:
            continue
        rad = abs(r)
        if not (0.0 < rad < 1.0):
            continue
        bw = -np.log(rad) * SR16 / np.pi
        if not (bw_lo <= bw <= bw_hi):
            continue
        f = np.arctan2(np.imag(r), np.real(r)) * SR16 / (2 * np.pi)
        if 120 < f < 4500:
            out.append((f, bw))
    return sorted(out)


def pick(cands, prev):
    best, bc = None, None
    fr = [c[0] for c in cands]
    for i in range(len(fr)):
        for j in range(i + 1, len(fr)):
            for k in range(j + 1, len(fr)):
                f = (fr[i], fr[j], fr[k])
                if not (150 <= f[0] <= 1100 and 600 <= f[1] <= 2900 and 1400 <= f[2] <= 4200):
                    continue
                if not (f[1] - f[0] > 100 and f[2] - f[1] > 150):
                    continue
                cost = (sum(abs(a - b) / max(b, 1) for a, b in zip(f, prev)) if prev
                        else abs(f[0] - 500) / 500 + abs(f[1] - 1500) / 1500 + abs(f[2] - 2500) / 2500)
                if bc is None or cost < bc:
                    best, bc = f, cost
    return best


def track(path, order, bw_lo, bw_hi, t1, t2):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
    y = y / (np.max(np.abs(y)) + 1e-12)
    if t1 and t2 and t2 > t1:
        a, b = int(t1 / 1000 * SR16), int(t2 / 1000 * SR16)
        a, b = max(0, a), min(len(y), b)
        if b - a > 800:
            y = y[a:b]
    win, hop = 400, 80
    frames = librosa.util.frame(y, frame_length=win, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    keep = frames[rms > max(rms.max() * 0.5, 0.02)]
    triple, traces = None, []
    for f in keep:
        c = poles(f, order, bw_lo, bw_hi)
        if len(c) < 3:
            continue
        triple = pick(c, triple)
        if triple:
            traces.append(triple)
    if not traces:
        return None
    arr = np.array(traces)
    return tuple(float(np.median(arr[:, i])) for i in range(3))


rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig")) if r["vid"] == VID and r["gid"] == "w"]
print(f"/uw/ women files: {len(rows)}\n")
print(f"{'order':>5} {'bw_hi':>6} {'n':>4} {'F1 med':>8} {'F1 |e|':>8} {'F2 med':>8} {'F2 |e|':>8} {'F1<800':>7}")
best = None
for order in (14, 16, 18, 20):
    for bw_hi in (600.0, 900.0, 1400.0):
        errs, used, sane = [], 0, 0
        for r in rows:
            p = os.path.join(AUDIO, f"{r['fid']}.wav")
            if not os.path.exists(p):
                continue
            ref = (num(r["F1"]), num(r["F2"]), num(r["F3"]))
            if any(v is None for v in ref):
                continue
            got = track(p, order, 40.0, bw_hi, num(r.get("Center1")), num(r.get("Center2")))
            if got is None:
                continue
            used += 1
            e = tuple(100 * (g - rf) / rf for g, rf in zip(got, ref))
            errs.append(e)
            if got[0] < 800:
                sane += 1
        if not errs:
            continue
        a = np.array(errs)
        score = np.mean(np.abs(a[:, 0])) + np.mean(np.abs(a[:, 1]))
        print(f"{order:>5} {bw_hi:>6.0f} {used:>4} {np.median(a[:,0]):+8.1f} {np.mean(np.abs(a[:,0])):8.1f} "
              f"{np.median(a[:,1]):+8.1f} {np.mean(np.abs(a[:,1])):8.1f} {sane:>6}/{used}")
        if best is None or score < best[0]:
            best = (score, order, bw_hi)
print(f"\nbest: order {best[1]}, bw_hi {best[2]:.0f} (combined |err| {best[0]:.1f})")
