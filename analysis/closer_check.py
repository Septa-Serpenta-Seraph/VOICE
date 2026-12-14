#!/usr/bin/env python3
"""Quantify "closer": what changed between before and after the aperiodicity fix.

Harmonic-to-noise ratio and spectral flatness on the voiced (vowel) frames only, plus the
per-vowel level, for the two renders of the same sentence.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf

FILES = {
    "before (hardcoded -30 dB)": "/mnt/data/nar-recal4/recal/line.wav",
    "after (genome targets)": "/mnt/data/nar-fixed/line.wav",
}
SR16 = 16000


def voiced_frames(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
    f0, voiced_flag, _ = librosa.pyin(y, fmin=70, fmax=400, sr=SR16, frame_length=1024)
    return y, f0, voiced_flag


print(f"{'version':<28} {'HNR dB':>8} {'flatness':>9} {'entropy':>8} {'vowel rms':>10} {'peak':>7}")
for label, p in FILES.items():
    y, f0, vf = voiced_frames(p)
    vf = np.nan_to_num(vf).astype(bool)
    if vf.sum() < 5:
        print(f"{label:<28} no voiced frames")
        continue
    # harmonic vs residual energy on voiced frames
    harm = librosa.effects.harmonic(y, margin=3.0)
    res = y - harm
    seg = vf[:min(len(vf), 1 + len(y) // 512)]
    idx = np.where(np.nan_to_num(seg).astype(bool))[0]
    a = int(idx[0] * 512) if len(idx) else 0
    b = int((idx[-1] + 1) * 512) if len(idx) else len(y)
    eh = float(np.mean(harm[a:b] ** 2))
    er = float(np.mean(res[a:b] ** 2))
    hnr = 10 * np.log10(eh / er) if er > 0 else float("inf")
    flat = float(np.mean(librosa.feature.spectral_flatness(y=y[a:b])))
    S = np.abs(librosa.stft(y[a:b])) ** 2
    P = S / (S.sum(axis=0, keepdims=True) + 1e-12)
    ent = float(np.mean(-np.sum(P * np.log2(P + 1e-12), axis=0)))
    rms = float(np.sqrt(np.mean(y[a:b] ** 2)))
    print(f"{label:<28} {hnr:8.1f} {flat:9.4f} {ent:8.2f} {rms:10.4f} {float(np.max(np.abs(y))):7.3f}")

print("\nper-vowel level (normalized to the loudest vowel in that file):")
for label, p in FILES.items():
    y, sr = sf.read(p)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
    spans = [(0.093, 0.221), (0.321, 0.516), (0.616, 0.744), (0.837, 1.032), (1.107, 1.234),
             (1.383, 1.545), (1.545, 1.740), (1.950, 2.145), (2.308, 2.435), (2.597, 2.775)]
    lv = []
    for t0, t1 in spans:
        seg = y[int(t0 * SR16):int(t1 * SR16)]
        lv.append(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0)
    m = max(lv) or 1.0
    print(f"  {label:<28} " + " ".join(f"{v/m:4.2f}" for v in lv))
