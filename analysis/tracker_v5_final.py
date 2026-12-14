#!/usr/bin/env python3
"""Tracker v5 — per-vowel method and order, chosen by validation.

Envelope peak picking beats root finding on the merged-pair vowels because merging produces
one broad peak instead of two rejected roots: /u/ F1 error went 47% -> 5.2% and /u/ F2
62% -> 18.1%. Roots remain better for /A/ and /V/ F2. So the tracker is per-vowel — the
reference bands always were.

Usage: tracker_v5_final.py validate | bands | compare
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
BANDS = "/home/adora/narusya-voice/data/hillenbrand_bands_v5.csv"
SR16 = 16000
WORDS = {"iy": "heed", "ih": "hid", "eh": "head", "ae": "had",
         "ah": "hod", "uh": "hud", "oo": "hood", "uw": "whod"}
RENDERS = ["/mnt/data/nar-r17/nat_*.wav", "/mnt/data/refcheck/*.wav"]

# vowel -> (method, LPC order)  — chosen by validation, see reviews/round_22
CFG = {
    "iy": ("env", 14), "ih": ("env", 14), "eh": ("env", 14), "ae": ("env", 14),
    "ah": ("pole", 14), "uh": ("pole", 14),
    "oo": ("env", 20), "uw": ("env", 20),
}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def poles(fr, order, bw_lo=40.0, bw_hi=1400.0):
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


def env_peaks(fr, order, n_fft=1024):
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
    got = []
    for i in peaks:
        f = freqs[lo + i]
        if all(abs(f - g) > 180 for g in got):
            got.append(f)
        if len(got) == 3:
            break
    return tuple(sorted(got)) if len(got) == 3 else None


def track(path, method, order, t1=None, t2=None):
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
        if method == "env":
            got = env_peaks(f, order)
        else:
            c = poles(f, order)
            got = pick(c, triple) if len(c) >= 3 else None
        if got:
            triple = got
            traces.append(got)
    if not traces:
        return None
    a = np.array(traces)
    return tuple(float(np.median(a[:, i])) for i in range(3))


def measure(fid, vid, t1, t2):
    m, o = CFG[vid]
    p = os.path.join(AUDIO, f"{fid}.wav")
    return track(p, m, o, t1, t2) if os.path.exists(p) else None


def rows_for(gid):
    return [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
            if r["gid"] == gid and r["vid"] in WORDS]


def validate():
    rows = rows_for("w")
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
    print("v5 per-vowel tracker vs the corpus's own measurements (women)\n")
    print(f"{'word':<8} {'cfg':>11} {'n':>4} {'cov':>5} {'F1 |e|':>8} {'F2 |e|':>8} {'F3 |e|':>8} "
          f"{'W10F1':>6} {'W10F2':>6}")
    allv = []
    for vid, word in WORDS.items():
        v = per.get(word, [])
        if not v:
            continue
        a = np.array(v)
        allv.append(a)
        total = len([r for r in rows if r["vid"] == vid])
        m, o = CFG[vid]
        print(f"{word:<8} {f'{m}{o}':>11} {len(a):>4} {100*len(a)/total:4.0f}% "
              f"{np.mean(np.abs(a[:,0])):8.1f} {np.mean(np.abs(a[:,1])):8.1f} "
              f"{np.mean(np.abs(a[:,2])):8.1f} {100*np.mean(np.abs(a[:,0])<=10):5.0f}% "
              f"{100*np.mean(np.abs(a[:,1])<=10):5.0f}%")
    a = np.vstack(allv)
    print(f"\n{'ALL':<8} {'':>11} {len(a):>4} {'':>5} {np.mean(np.abs(a[:,0])):8.1f} "
          f"{np.mean(np.abs(a[:,1])):8.1f} {np.mean(np.abs(a[:,2])):8.1f} "
          f"{100*np.mean(np.abs(a[:,0])<=10):5.0f}% {100*np.mean(np.abs(a[:,1])<=10):5.0f}%")


def bands():
    out = [["word", "group", "n", "cfg", "F1_med", "F1_p10", "F1_p90", "F2_med", "F2_p10",
            "F2_p90", "F3_med", "F3_p10", "F3_p90"]]
    for gid, gname in (("w", "women"), ("m", "men")):
        for vid, word in WORDS.items():
            vals = []
            for r in rows_for(gid):
                if r["vid"] != vid:
                    continue
                got = measure(r["fid"], vid, num(r.get("Center1")), num(r.get("Center2")))
                if got:
                    vals.append(got)
            if not vals:
                continue
            a = np.array(vals)
            m, o = CFG[vid]
            row = [word, gname, str(len(vals)), f"{m}{o}"]
            for i in range(3):
                row += [f"{np.median(a[:,i]):.0f}", f"{np.percentile(a[:,i],10):.0f}",
                        f"{np.percentile(a[:,i],90):.0f}"]
            out.append(row)
    with open(BANDS, "w", newline="") as fh:
        csv.writer(fh).writerows(out)
    print(f"wrote {BANDS} ({len(out)-1} rows)")
    for row in out[:1 + 8]:
        print("  " + "  ".join(f"{c:>7}" for c in row))


def compare():
    band = {}
    for r in csv.DictReader(open(BANDS)):
        band[(r["word"], r["group"])] = (float(r["F1_med"]), float(r["F1_p10"]), float(r["F1_p90"]),
                                         float(r["F2_med"]), float(r["F2_p10"]), float(r["F2_p90"]),
                                         int(r["n"]))
    print("our renders vs the human bands — same instrument, per vowel\n")
    print(f"{'file':<14} {'F1':>6} {'F2':>6}  {'F1 vs women [p10,p90]':>26} {'F2 vs women':>26}")
    for pat in RENDERS:
        for path in sorted(glob.glob(pat)):
            name = os.path.basename(path).replace(".wav", "")
            word = next((w for w in WORDS.values() if w in name), None)
            if not word:
                continue
            vid = next(k for k, v in WORDS.items() if v == word)
            got = track(path, *CFG[vid])
            if got is None:
                print(f"{name:<14} unmeasurable")
                continue
            b = band.get((word, "women"))
            if not b:
                continue
            inside1 = "in" if b[1] <= got[0] <= b[2] else ("low" if got[0] < b[1] else "high")
            inside2 = "in" if b[4] <= got[1] <= b[5] else ("low" if got[1] < b[4] else "high")
            print(f"{name:<14} {got[0]:6.0f} {got[1]:6.0f}  "
                  f"{f'{got[0]-b[0]:+.0f} [{b[1]:.0f},{b[2]:.0f}] {inside1}':>26} "
                  f"{f'{got[1]-b[3]:+.0f} [{b[4]:.0f},{b[5]:.0f}] {inside2}':>26}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "validate"
    {"validate": validate, "bands": bands, "compare": compare}[mode]()
