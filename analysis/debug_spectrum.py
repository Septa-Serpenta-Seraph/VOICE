#!/usr/bin/env python3
"""Does the rendered audio actually lack F2, or is the tracker misreading it?

Measured: plan-path /i/ reads F2 ~1540 while its own formant track says 2350 and the
resonator primitive is correct. Print the raw spectral peaks of the vowel window before
trusting either number.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))

from tracker_v5_final import env_peaks  # noqa: E402

SR16 = 16000


def load(path, t0=None, t1=None):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
    y = y / (np.max(np.abs(y)) + 1e-12)
    if t0 is not None:
        y = y[int(t0 * SR16):int(t1 * SR16)]
    return y


def top_peaks(y, n=6, order=14):
    win, hop = 400, 80
    fr = librosa.util.frame(y, frame_length=win, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in fr])
    keep = fr[rms >= np.quantile(rms, 0.5)]
    # averaged LPC envelope
    ws = np.linspace(0, np.pi, 1024)
    z = np.exp(-1j * ws)
    acc = np.zeros(1024)
    for f in keep:
        a = librosa.lpc(f * np.hamming(win), order=order)
        A = np.zeros_like(z, dtype=complex)
        for i, c in enumerate(a):
            A += c * z ** i
        acc += 1.0 / (np.abs(A) + 1e-12)
    env = acc / max(len(keep), 1)
    freqs = ws * SR16 / (2 * np.pi)
    lo, hi = np.searchsorted(freqs, 150), np.searchsorted(freqs, 5000)
    seg = env[lo:hi]
    pk = [i for i in range(1, len(seg) - 1) if seg[i] > seg[i - 1] and seg[i] >= seg[i + 1]]
    pk.sort(key=lambda i: -seg[i])
    return [(round(float(freqs[lo + i])), round(float(seg[i] / seg.max()), 3)) for i in pk[:n]]


FILES = {
    "plan-path (today)": "/mnt/data/nar-recal3/old/hvd_heed.wav",
    "shipped Nov 19": "/mnt/data/nar-r17/wavs/hvd_heed.wav",
    "sustained /i/ (target 2350)": "/mnt/data/nar-recal/sustained_i.wav",
}
for name, p in FILES.items():
    y = load(p, 0.15, 0.35)
    print(f"--- {name} ---")
    print(f"    tracker says: {env_peaks(librosa.util.frame(y, frame_length=400, hop_length=80).T[10], 14)}")
    print(f"    strongest envelope peaks (Hz, relative height): {top_peaks(y)}")
