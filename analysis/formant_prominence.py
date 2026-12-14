#!/usr/bin/env python3
"""Formant PROMINENCE: how far do the vowel's peaks stand above the gaps between them?

Adora hears "an aaaah with a hand over the mouth" even where the measured formants are correct.
Formant *positions* can be right while the peaks are too broad and shallow to color the vowel —
four summed resonators add their skirts together. Measure peak-to-gap ratio on the spectral
envelope: a real voice's formants stand 10-20 dB over the inter-formant valleys.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
from scipy.fft import dct, idct

SR = 16000
NFFT = 2048
LIFTER = 30  # cepstral coefficients kept -> envelope smoothness


def envelope(y, sr=SR):
    y = y - y.mean()
    if sr != SR:
        y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR)
    if len(y) < NFFT:
        y = np.pad(y, (0, NFFT - len(y)))
    w = np.hanning(len(y))
    S = np.abs(np.fft.rfft(y * w, n=NFFT))
    logS = np.log(S + 1e-12)
    c = dct(logS)
    c[LIFTER:] = 0
    env = np.exp(idct(c))
    f = np.fft.rfftfreq(NFFT, 1 / SR)
    return f, env


def prominence(y, sr, formants):
    """Peak level at each formant minus the deepest gap on either side within +/-40% F."""
    f, env = envelope(y, sr)
    db = 20 * np.log10(env + 1e-12)
    out = []
    for target in formants:
        near = np.abs(f - target) < 0.12 * target
        if not near.any():
            out.append(None)
            continue
        peak_i = np.argmax(np.where(near, db, -999))
        pk = db[peak_i]
        # gap search: 15-45% of the formant away on both sides
        lo = (f > target * 0.55) & (f < target * 0.85)
        hi = (f > target * 1.15) & (f < target * 1.45)
        vals = [db[lo].min() if lo.any() else pk, db[hi].min() if hi.any() else pk]
        out.append(round(float(pk - max(vals)), 1))
    return out


CASES = [
    ("synth 'heed'", "/mnt/data/nar-fixed/hvd_heed.wav", (407, 2698, 3420)),
    ("synth 'had'", "/mnt/data/nar-fixed/hvd_had.wav", (626, 2072, 2920)),
    ("synth 'hod'", "/mnt/data/nar-fixed/hvd_hod.wav", (810, 1529, 2820)),
    ("synth 'This is the moon.' (u part)", "/mnt/data/oracle_fixed/moon.wav", (454, 1095, 2670)),
    ("human woman 'heed'", "/mnt/data/hillenbrand/audio/w01iy.wav", (437, 2761, 3640)),
    ("human woman 'had'", "/mnt/data/hillenbrand/audio/w01ae.wav", (680, 2072, 2933)),
    ("human woman 'hod'", "/mnt/data/hillenbrand/audio/w01ah.wav", (810, 1529, 2849)),
    ("azelma line (understood easily)", "/mnt/data/azelma_line.wav", (450, 1500, 2700)),
]

print(f"{'clip':<38} {'F1':>7} {'F2':>7} {'F3':>7}   (dB over the nearest gap)")
for label, path, fmts in CASES:
    if not os.path.exists(path):
        print(f"{label:<38} (missing)")
        continue
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    # measure on the loudest 40 ms of voiced material
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR)
    win = int(0.04 * SR)
    n = len(y) // win
    best, best_rms = None, -1
    for i in range(max(1, n)):
        seg = y[i * win:(i + 1) * win]
        r = float(np.sqrt(np.mean(seg ** 2)))
        if r > best_rms:
            best, best_rms = seg, r
    p = prominence(best, SR, fmts)
    print(f"{label:<38} " + " ".join(f"{v if v is not None else float('nan'):7.1f}" for v in p))
print("\nFormants stand this far above the gap on each side, in dB, on the loudest 40 ms frame.")
