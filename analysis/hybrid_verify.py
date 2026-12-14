#!/usr/bin/env python3
"""Did the hybrid call path really use my own voice for 'Good night.'?

md5 cannot survive transcoding, so compare duration, pitch register, and the normalised
cross-correlation of the delivered audio against my own phrase render.
"""
import sys

import librosa
import numpy as np
import soundfile as sf

CASES = [
    ("delivered 'Good night.' (hybrid)", "/mnt/data/hybrid_verify_goodnight.ogg"),
    ("delivered fallback sentence", "/mnt/data/hybrid_verify_fallback.ogg"),
]
REFS = [
    ("my own 'Good night.' render", "/home/adora/.hermes/voice/call_phrases/own_good_night.wav"),
]


def load(p):
    y, sr = sf.read(p)
    if y.ndim > 1:
        y = y.mean(1)
    return librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000), 16000


def f0(y, sr):
    v = librosa.yin(y, fmin=70, fmax=400, sr=sr)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if len(v) else float("nan")


def xcorr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    n = min(len(a), len(b))
    if n < 1600:
        return float("nan")
    a, b = a[:n], b[:n]
    best = -1.0
    for shift in range(0, max(1, len(a) - n + 1), 80):
        seg = a[shift:shift + n]
        d = np.linalg.norm(seg) * np.linalg.norm(b)
        if d > 0:
            best = max(best, float(np.dot(seg, b) / d))
        if shift == 0:
            break
    m = min(len(a), len(b))
    aa, bb = a[:m], b[:m]
    denom = np.linalg.norm(aa) * np.linalg.norm(bb)
    return float(np.dot(aa, bb) / denom) if denom else float("nan")


print(f"{'clip':<36} {'dur':>6} {'f0':>7} {'corr vs my Good night':>22}")
ref, sr = load(REFS[0][1])
for label, path in CASES:
    y, _ = load(path)
    c = xcorr(y, ref)
    print(f"{label:<36} {len(y)/sr:6.2f} {f0(y, sr):7.1f} {c:22.3f}")
print("\nmy own render for reference:")
print(f"{REFS[0][0]:<36} {len(ref)/sr:6.2f} {f0(ref, sr):7.1f} {xcorr(ref, ref):22.3f}")
