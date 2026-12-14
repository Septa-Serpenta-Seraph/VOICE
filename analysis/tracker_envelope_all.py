#!/usr/bin/env python3
"""Does the LPC *envelope* beat LPC *roots* on the merged-pair vowels?

Root-finding fails on /u/ because F1 and F2 merge into one wide pole that the bandwidth
window rejects. Peaks of the LPC envelope survive merging, because merging just means one
broad peak — which is still recoverable if the envelope's second peak is tracked instead of
insisted on.

Test only on the two vowels the root method cannot clear: /uw/ (who'd) and /oo/ (hood).
"""
import csv
import os

import librosa
import numpy as np
import soundfile as sf

CSV = "/mnt/data/hillenbrand/vowdata.csv"
AUDIO = "/mnt/data/hillenbrand/audio"
SR16 = 16000


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def envelope_peaks(fr, order, grid=None, n_fft=1024):
    a = librosa.lpc(fr * np.hamming(len(fr)), order=order)
    w = np.linspace(0, np.pi, n_fft)
    z = np.exp(-1j * w)
    A = np.zeros_like(z, dtype=complex)
    for i, c in enumerate(a):
        A += c * z ** i
    env = 1.0 / (np.abs(A) + 1e-12)
    freqs = w * SR16 / (2 * np.pi)
    lo, hi = np.searchsorted(freqs, 150), np.searchsorted(freqs, 4500)
    seg = env[lo:hi]
    peaks = [i for i in range(1, len(seg) - 1) if seg[i] > seg[i - 1] and seg[i] >= seg[i + 1]]
    peaks.sort(key=lambda i: -seg[i])
    picked = []
    for i in peaks:
        f = freqs[lo + i]
        if all(abs(f - g) > 180 for g in picked):
            picked.append(f)
        if len(picked) == 3:
            break
    return tuple(sorted(picked)) if len(picked) == 3 else None


def track(path, order, t1=None, t2=None):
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
    out = []
    for f in keep:
        got = envelope_peaks(f, order)
        if got:
            out.append(got)
    if not out:
        return None
    a = np.array(out)
    return tuple(float(np.median(a[:, i])) for i in range(3))


rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
        if r["gid"] == "w" and r["vid"] in ("iy","ih","eh","ae","ah","uh","oo","uw")]
print("LPC-envelope peak picking, ALL EIGHT VOWELS (women) vs the corpus\n")
print(f"{'vowel':<6} {'order':>5} {'n':>4} {'F1 |e|':>8} {'F2 |e|':>8} {'F3 |e|':>8} {'W10F1':>6} {'W10F2':>6}")
best = {}
for vid in ("iy","ih","eh","ae","ah","uh","oo","uw"):
    for order in (14, 20):
        errs = []
        for r in rows:
            if r["vid"] != vid:
                continue
            ref = tuple(num(r[k]) for k in ("F1", "F2", "F3"))
            if any(v is None for v in ref):
                continue
            got = track(os.path.join(AUDIO, f"{r['fid']}.wav"), order,
                        num(r.get("Center1")), num(r.get("Center2")))
            if got is None:
                continue
            errs.append(tuple(100 * (g - rf) / rf for g, rf in zip(got, ref)))
        a = np.array(errs)
        s = float(np.mean(np.abs(a[:, 0])) + np.mean(np.abs(a[:, 1])))
        print(f"{vid:<6} {order:>5} {len(a):>4} {np.mean(np.abs(a[:,0])):8.1f} {np.mean(np.abs(a[:,1])):8.1f} "
              f"{np.mean(np.abs(a[:,2])):8.1f} {100*np.mean(np.abs(a[:,0])<=10):5.0f}% "
              f"{100*np.mean(np.abs(a[:,1])<=10):5.0f}%")
        if vid not in best or s < best[vid][0]:
            best[vid] = (s, order)
print()
for vid, (s, o) in best.items():
    print(f"best for /{vid}/: order {o} (combined |err| {s:.1f})")
