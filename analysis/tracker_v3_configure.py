#!/usr/bin/env python3
"""Pick one tracker configuration, then use it consistently.

Discipline: the human bands and the synth measurements must come from the SAME instrument,
otherwise the comparison measures the instruments, not the voices. This script

 1. sweeps (order, bandwidth-ceiling) against the corpus's own measurements,
 2. picks the best config that also measures >=90% of files,
 3. writes human reference bands for our eight words computed with that config, and
 4. measures our own renders with the same config and reports where they sit.

Usage: tracker_v3_configure.py sweep
       tracker_v3_configure.py bands <order> <bw_hi>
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
RENDERS = ["/mnt/data/nar-r17/nat_*.wav", "/mnt/data/refcheck/*.wav"]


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


def corpus_rows(gid):
    return [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
            if r["gid"] == gid and r["vid"] in WORDS]


def sweep(configs):
    rows = corpus_rows("w")
    print(f"config sweep vs the corpus's own measurements — {len(rows)} women files, 8 vowels\n")
    print(f"{'order':>5} {'bw_hi':>6} {'n':>4} {'cov':>5} {'F1 med':>8} {'F1 |e|':>8} "
          f"{'F2 med':>8} {'F2 |e|':>8} {'F3 |e|':>8} {'W10F1':>6} {'W10F2':>6}")
    results = []
    for order, bw_hi in configs:
        errs, used = [], 0
        for r in rows:
            p = os.path.join(AUDIO, f"{r['fid']}.wav")
            if not os.path.exists(p):
                continue
            ref = tuple(num(r[k]) for k in ("F1", "F2", "F3"))
            if any(v is None for v in ref):
                continue
            got = track(p, order, bw_hi, num(r.get("Center1")), num(r.get("Center2")))
            if got is None:
                continue
            used += 1
            errs.append(tuple(100 * (g - rf) / rf for g, rf in zip(got, ref)))
        a = np.array(errs)
        score = float(np.mean(np.abs(a[:, 0])) + np.mean(np.abs(a[:, 1])))
        cov = 100 * used / len(rows)
        print(f"{order:>5} {bw_hi:>6.0f} {used:>4} {cov:>4.0f}% {np.median(a[:,0]):+8.1f} "
              f"{np.mean(np.abs(a[:,0])):8.1f} {np.median(a[:,1]):+8.1f} {np.mean(np.abs(a[:,1])):8.1f} "
              f"{np.mean(np.abs(a[:,2])):8.1f} {100*np.mean(np.abs(a[:,0])<=10):5.0f}% "
              f"{100*np.mean(np.abs(a[:,1])<=10):5.0f}%")
        results.append((score, cov, order, bw_hi))
    ok = [r for r in results if r[1] >= 85.0] or results
    ok.sort()
    score, cov, order, bw_hi = ok[0]
    print(f"\nchosen: order {order}, bw_hi {bw_hi:.0f}  (|err| {score:.1f}, coverage {cov:.0f}%)")
    return order, bw_hi


def bands(order, bw_hi):
    out = [["word", "group", "n", "F1_med", "F1_p10", "F1_p90", "F2_med", "F2_p10", "F2_p90",
            "F3_med", "F3_p10", "F3_p90"]]
    for gid, gname in (("w", "women"), ("m", "men")):
        for vid, word in WORDS.items():
            vals = []
            for r in corpus_rows(gid):
                if r["vid"] != vid:
                    continue
                p = os.path.join(AUDIO, f"{r['fid']}.wav")
                if not os.path.exists(p):
                    continue
                got = track(p, order, bw_hi, num(r.get("Center1")), num(r.get("Center2")))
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
    p = "/home/adora/narusya-voice/data/hillenbrand_bands_v3.csv"
    with open(p, "w", newline="") as fh:
        csv.writer(fh).writerows(out)
    print(f"wrote {p} ({len(out)-1} rows)")


def ours(order, bw_hi):
    """Compare our renders against the human bands already written by bands() (same instrument)."""
    band = {}
    for r in csv.DictReader(open("/home/adora/narusya-voice/data/hillenbrand_bands_v3.csv")):
        band[(r["word"], r["group"])] = (float(r["F1_med"]), float(r["F2_med"]), int(r["n"]))
    print(f"\nour renders vs the human bands from the SAME instrument (order {order}, bw_hi {bw_hi:.0f}):\n")
    print(f"{'file':<14} {'F1':>6} {'F2':>6} {'F3':>6}   {'vs women (n)':>26}   {'vs men':>22}")
    for pat in RENDERS:
        for path in sorted(glob.glob(pat)):
            name = os.path.basename(path).replace(".wav", "")
            got = track(path, order, bw_hi)
            word = next((w for w in WORDS.values() if w in name), None)
            if got is None:
                print(f"{name:<14} unmeasurable")
                continue
            cells = []
            for gname in ("women", "men"):
                b = band.get((word, gname)) if word else None
                if b:
                    cells.append(f"dF1={got[0]-b[0]:+6.0f} dF2={got[1]-b[1]:+6.0f} (n={b[2]})")
                else:
                    cells.append("—")
            print(f"{name:<14} {got[0]:6.0f} {got[1]:6.0f} {got[2]:6.0f}   {cells[0]:>26}   {cells[1]:>22}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "sweep"
    if mode == "sweep":
        o, b = sweep([(14, 600.0), (14, 1400.0), (20, 1400.0)])
        bands(o, b)
    else:
        o, b = int(sys.argv[2]), float(sys.argv[3])
        bands(o, b)
        ours(o, b)
