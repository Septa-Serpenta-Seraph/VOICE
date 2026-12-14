#!/usr/bin/env python3
"""Tracker v3: the bandwidth filter was the bug.

v1/v2 rejected poles with |r| >= 0.995. For a root at radius r the formant bandwidth is
    B = -ln(r) * fs / pi
so |r| = 0.995 is B ~= 25 Hz — the filter was throwing away every genuine formant pole
(real bandwidths are 50-150 Hz) and keeping only near-perfectly-narrow artifacts. That is
why /i/ F1 went missing and /u/'s merged pair collapsed.

v3 keeps poles by an explicit bandwidth window, sweeps the LPC order, and picks the order
by validation against the corpus's own hand-corrected measurements on women's files.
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
SR16 = 16000


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def poles_bw(fr, order, sr16=SR16, bw_lo=40.0, bw_hi=600.0):
    a = librosa.lpc(fr * np.hamming(len(fr)), order=order)
    out = []
    for r in np.roots(a):
        if np.imag(r) <= 0.0:
            continue
        rad = abs(r)
        if rad <= 0.0 or rad >= 1.0:
            continue
        bw = -np.log(rad) * sr16 / np.pi
        if not (bw_lo <= bw <= bw_hi):
            continue
        f = np.arctan2(np.imag(r), np.real(r)) * sr16 / (2 * np.pi)
        if 150 < f < 4500:
            out.append((f, bw))
    return sorted(out)


def pick_triple(cands, prev):
    best, best_cost = None, None
    freqs = [c[0] for c in cands]
    for i in range(len(freqs)):
        for j in range(i + 1, len(freqs)):
            for k in range(j + 1, len(freqs)):
                f = (freqs[i], freqs[j], freqs[k])
                if not (180 <= f[0] <= 1100 and 600 <= f[1] <= 2900 and 1400 <= f[2] <= 4200):
                    continue
                if not (f[1] - f[0] > 120 and f[2] - f[1] > 180):
                    continue
                if prev is None:
                    cost = abs(f[0] - 500) / 500 + abs(f[1] - 1500) / 1500 + abs(f[2] - 2500) / 2500
                else:
                    cost = sum(abs(a - b) / max(b, 1) for a, b in zip(f, prev))
                if best_cost is None or cost < best_cost:
                    best, best_cost = f, cost
    return best


def track(path, order, t_start_ms=None, t_end_ms=None):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
    y = y / (np.max(np.abs(y)) + 1e-12)
    if t_start_ms is not None and t_end_ms is not None and t_end_ms > t_start_ms:
        a, b = int(t_start_ms / 1000 * SR16), int(t_end_ms / 1000 * SR16)
        a, b = max(0, a), min(len(y), b)
        if b - a > 800:
            y = y[a:b]
    win, hop = 400, 80
    frames = librosa.util.frame(y, frame_length=win, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    keep = frames[rms > max(rms.max() * 0.5, 0.02)]
    triple, traces = None, []
    for fr in keep:
        cands = poles_bw(fr, order)
        if len(cands) < 3:
            continue
        triple = pick_triple(cands, triple)
        if triple:
            traces.append(triple)
    if not traces:
        return None
    arr = np.array(traces)
    return tuple(float(np.median(arr[:, i])) for i in range(3))


def evaluate(order, group="women", limit=None):
    rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))]
    gids = {"women": ("w",), "men": ("m",)}[group]
    sel = [r for r in rows if r["gid"] in gids and r["vid"] in OUR_VOWELS]
    if limit:
        sel = sel[:limit]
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
        got = track(path, order, num(r.get("Center1")), num(r.get("Center2")))
        if got is None:
            continue
        used += 1
        e = tuple(100 * (g - ref[k]) / ref[k] for k, g in zip(errs, got))
        for k, v in zip(errs, e):
            errs[k].append(v)
        per_word.setdefault(OUR_VOWELS[r["vid"]], []).append(e)
    return used, errs, per_word


if __name__ == "__main__":
    orders = [int(x) for x in (sys.argv[1:] or ["14", "16", "18", "20"])]
    print("order sweep, women, our eight vowels — error vs the corpus's own measurements\n")
    print(f"{'order':>5} {'n':>4} {'F1 med':>8} {'F1 |e|':>8} {'F2 med':>8} {'F2 |e|':>8} "
          f"{'F3 med':>8} {'F3 |e|':>8} {'W10 F1':>7} {'W10 F2':>7}")
    best = None
    for o in orders:
        used, errs, per = evaluate(o)
        m = {k: (float(np.median(v)), float(np.mean(np.abs(v)))) for k, v in errs.items()}
        w10 = {k: 100 * float(np.mean(np.abs(np.array(v)) <= 10)) for k, v in errs.items()}
        score = m["F2"][1] + m["F1"][1]
        print(f"{o:>5} {used:>4} {m['F1'][0]:+8.1f} {m['F1'][1]:8.1f} {m['F2'][0]:+8.1f} "
              f"{m['F2'][1]:8.1f} {m['F3'][0]:+8.1f} {m['F3'][1]:8.1f} {w10['F1']:6.0f}% {w10['F2']:6.0f}%")
        if best is None or score < best[0]:
            best = (score, o, per)

    score, o, per = best
    print(f"\nbest order by combined |err|: {o}\n")
    print(f"{'word':<8} {'n':>4} {'F1 med':>8} {'F1 |e|':>8} {'F2 med':>8} {'F2 |e|':>8} {'F3 med':>8} {'F3 |e|':>8}")
    for w, vals in sorted(per.items()):
        a = np.array(vals)
        print(f"{w:<8} {len(a):>4} {np.median(a[:, 0]):+8.1f} {np.mean(np.abs(a[:, 0])):8.1f} "
              f"{np.median(a[:, 1]):+8.1f} {np.mean(np.abs(a[:, 1])):8.1f} "
              f"{np.median(a[:, 2]):+8.1f} {np.mean(np.abs(a[:, 2])):8.1f}")
