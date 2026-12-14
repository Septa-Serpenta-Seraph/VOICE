#!/usr/bin/env python3
"""Where does our reference voice sit against real talkers?

Reads the Hillenbrand measurement table (1,668 utterances, 139 talkers) for the eight
hVd words we use as our carrier frame, prints the human F1/F2/F3/f0 bands per gender,
then measures our own renders (the pocket-tts clone we have been calling "natural")
and reports how far each sits from the women's band and the men's band.
"""
import csv
import glob
import os

import librosa
import numpy as np
import soundfile as sf

CSV = "/mnt/data/hillenbrand/vowdata.csv"
WORDS = {  # our filename fragment -> Hillenbrand vowel id
    "heed": "iy", "hid": "ih", "head": "eh", "had": "ae",
    "hod": "ah", "hud": "uh", "hood": "oo", "whod": "uw",
}
ORD = ["F1", "F2", "F3", "f0"]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


rows = list(csv.DictReader(open(CSV)))
gid_name = {"m": "men", "w": "women", "b": "boys", "g": "girls"}

print("=== human reference bands (Hillenbrand 1995), the eight words we grade on ===\n")
print(f"{'word':<7} {'vid':<4} {'grp':<6} {'n':>3}  " +
      "  ".join(f"{k:>18}" for k in ORD))
bands = {}
for word, vid in WORDS.items():
    for gid in ("w", "m"):
        sel = [r for r in rows if r["vid"] == vid and r["gid"] == gid]
        vals = {k: np.array([num(r[k]) for r in sel if num(r[k]) is not None]) for k in ORD}
        bands[(word, gid)] = {k: (float(np.mean(v)) if len(v) else float("nan"),
                                  float(np.percentile(v, 10)) if len(v) else float("nan"),
                                  float(np.percentile(v, 90)) if len(v) else float("nan"))
                              for k, v in vals.items()}
        cells = []
        for k in ORD:
            m, lo, hi = bands[(word, gid)][k]
            cells.append(f"{m:6.0f} [{lo:4.0f},{hi:4.0f}]" if m == m else "        n/a    ")
        print(f"{word:<7} {vid:<4} {gid_name[gid]:<6} {len(sel):>3}  " + "  ".join(cells))


def lpc_formants(path, order=14, sr16=16000):
    """Steady-state median F1/F2/F3 over the loudest frames, LPC order 14 at 16 kHz."""
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=sr16)
    y = y / (np.max(np.abs(y)) + 1e-12)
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


print("\n=== our renders, measured the same way ===\n")
print(f"{'file':<26} {'F1':>6} {'F2':>6} {'F3':>6}   {'vs women':>26}   {'vs men':>22}")
for pat in ("/mnt/data/nar-r17/nat_*.wav", "/mnt/data/refcheck/*.wav"):
    for path in sorted(glob.glob(pat)):
        base = os.path.basename(path).replace(".wav", "")
        key = base.split("_")[0].replace("nat", "")
        word = next((w for w in WORDS if w in base), None)
        if word is None:
            continue
        got = lpc_formants(path)
        if got is None:
            print(f"{base:<26} could not measure formants")
            continue
        f1, f2, f3 = got
        out = []
        for gid in ("w", "m"):
            b = bands[(word, gid)]
            d1 = f1 - b["F1"][0]
            d2 = f2 - b["F2"][0]
            out.append(f"dF1={d1:+6.0f} dF2={d2:+6.0f}")
        print(f"{base:<26} {f1:6.0f} {f2:6.0f} {f3:6.0f}   {out[0]:>26}   {out[1]:>22}")
