#!/usr/bin/env python3
"""Tracker v4: per-vowel configuration.

v3 showed no single (order, bandwidth-ceiling) serves all eight vowels: order 14 is right
for seven of them, order 20 is the only thing that tames /u/, and order 20 destroys the
other seven (F1 within-10% falls 72% -> 13%). The reference bands are per-vowel already,
so the tracker may be too.

This runs the per-vowel table, then rewrites the human bands with it (bands for the synth
must come from the same configuration the synth is measured with).

Usage: tracker_v4_pervowel.py validate
       tracker_v4_pervowel.py bands
"""
import csv
import glob
import os
import sys

import librosa
import numpy as np
import soundfile as sf

CSV = "/mnt/data/hillenbrand/vowdata.csv"
AUDIO = "/mnt/data/hillenbrand/audio"
SR16 = 16000
WORDS = {"iy": "heed", "ih": "hid", "eh": "head", "ae": "had",
         "ah": "hod", "uh": "hud", "oo": "hood", "uw": "whod"}

# vowel id -> (LPC order, bandwidth ceiling Hz)
CFG = {
    "iy": (14, 1400.0), "ih": (14, 1400.0), "eh": (14, 1400.0), "ae": (14, 1400.0),
    "ah": (14, 1400.0), "uh": (14, 1400.0),
    "oo": (18, 1400.0), "uw": (20, 1400.0),
}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def poles(fr, order, bw_lo=40.0, bw_hi=600.0):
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


def track(path, order, bw_hi, t1=None, t2=None):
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
        c = poles(f, order, 40.0, bw_hi)
        if len(c) < 3:
            continue
        triple = pick(c, triple)
        if triple:
            traces.append(triple)
    if not traces:
        return None
    arr = np.array(traces)
    return tuple(float(np.median(arr[:, i])) for i in range(3))


def measure(fid, vid, t1, t2):
    order, bw_hi = CFG[vid]
    p = os.path.join(AUDIO, f"{fid}.wav")
    if not os.path.exists(p):
        return None
    return track(p, order, bw_hi, t1, t2)


def corpus():
    return [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
            if r["vid"] in WORDS and r["gid"] in ("w", "m")]


def validate():
    rows = [r for r in corpus() if r["gid"] == "w"]
    per = {}
    for r in rows:
        ref = tuple(num(r[k]) for k in ("F1", "F2", "F3"))
        if any(v is None for v in ref):
            continue
        got = measure(r["fid"], r["vid"], num(r.get("Center1")), num(r.get("Center2")))
        if got is None:
            continue
        per.setdefault(WORDS[r["vid"]], []).append(
            tuple(100 * (g - rf) / rf for g, rf in zip(got, ref)))
    print("v4 per-vowel tracker vs the corpus's own measurements (women, 8 vowels)\n")
    print(f"{'word':<8} {'cfg':>8} {'n':>4} {'cov':>5} {'F1 |e|':>8} {'F2 |e|':>8} {'F3 |e|':>8} "
          f"{'W10 F1':>7} {'W10 F2':>7}")
    allv = []
    for vid, word in WORDS.items():
        vals = per.get(word, [])
        if not vals:
            continue
        a = np.array(vals)
        allv.append(a)
        total = len([r for r in rows if WORDS[r["vid"]] == word])
        o, b = CFG[vid]
        print(f"{word:<8} {f'{o}/{b:.0f}':>8} {len(a):>4} {100*len(a)/total:4.0f}% "
              f"{np.mean(np.abs(a[:,0])):8.1f} {np.mean(np.abs(a[:,1])):8.1f} {np.mean(np.abs(a[:,2])):8.1f} "
              f"{100*np.mean(np.abs(a[:,0])<=10):6.0f}% {100*np.mean(np.abs(a[:,1])<=10):6.0f}%")
    a = np.vstack(allv)
    print(f"\n{'ALL':<8} {'':>8} {len(a):>4} {'':>5} "
          f"{np.mean(np.abs(a[:,0])):8.1f} {np.mean(np.abs(a[:,1])):8.1f} {np.mean(np.abs(a[:,2])):8.1f} "
          f"{100*np.mean(np.abs(a[:,0])<=10):6.0f}% {100*np.mean(np.abs(a[:,1])<=10):6.0f}%")


def bands():
    out = [["word", "group", "n", "F1_med", "F1_p10", "F1_p90", "F2_med", "F2_p10", "F2_p90",
            "F3_med", "F3_p10", "F3_p90"]]
    for gid, gname in (("w", "women"), ("m", "men")):
        for vid, word in WORDS.items():
            vals = []
            for r in corpus():
                if r["gid"] != gid or r["vid"] != vid:
                    continue
                got = measure(r["fid"], vid, num(r.get("Center1")), num(r.get("Center2")))
                if got:
                    vals.append(got)
            if not vals:
                continue
            a = np.array(vals)
            row = [word, gname, str(len(vals))]
            for i in range(3):
                row += [f"{np.median(a[:,i]):.0f}", f"{np.percentile(a[:,i],10):.0f}",
                        f"{np.percentile(a[:,i],90):.0f}"]
            out.append(row)
    p = "/home/adora/narusya-voice/data/hillenbrand_bands_v4.csv"
    with open(p, "w", newline="") as fh:
        csv.writer(fh).writerows(out)
    print(f"wrote {p} ({len(out)-1} rows)")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "validate"
    if mode == "validate":
        validate()
    else:
        bands()
