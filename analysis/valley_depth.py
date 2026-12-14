#!/usr/bin/env python3
"""A ruler that intonation cannot fool.

Median-filter HNR penalises legitimate f0 movement (my last measurement's flaw: the real path's
source measures 16 dB instead of 19 dB mostly because its f0 glides 212 -> 172 Hz). Inside a
40 ms window f0 is essentially constant, so measure the thing that actually defines a voiced
sound: how deep the spectral valleys BETWEEN harmonics are.

    valley depth = mean(harmonic peak dB) - mean(inter-harmonic valley dB)

Clean synthetic voice: deep valleys. Buzzy/aliased/noisy voice: shallow. Human speech sits in
between. No intonation confound, no median filters.
"""
import os
import sys

import numpy as np
import soundfile as sf

W = 8192
REF = {
    "phase1 continuous /i/": ("/mnt/data/nar-noise-test/a_continuous_i.wav", None),
    "plan path single /i/": ("/mnt/data/nar-noise-test/b_plan_i.wav", None),
    "plan path 'heed'": ("/mnt/data/nar-fixed/hvd_heed.wav", None),
    "human woman 'heed'": ("/mnt/data/hillenbrand/audio/w01iy.wav", None),
    "human woman 'had'": ("/mnt/data/hillenbrand/audio/w01ae.wav", None),
    "sentence vowel ə @0.157": ("/mnt/data/nar-fixed/line.wav", 0.157),
    "sentence vowel u @0.418": ("/mnt/data/nar-fixed/line.wav", 0.418),
    "sentence vowel i @2.047": ("/mnt/data/nar-fixed/line.wav", 2.047),
    "why_not_speech no_ap": ("/mnt/data/nar-variants/no_aperiodicity.wav", 0.157),
}


def f0_of(x, sr):
    # autocorrelation peak, 60-400 Hz
    x = x - x.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    lo, hi = int(sr / 400), int(sr / 60)
    k = lo + int(np.argmax(ac[lo:hi]))
    return sr / k


def valley_depth(x, sr):
    if sr != 48000:
        import librosa
        x = librosa.resample(x.astype(np.float64), orig_sr=sr, target_sr=48000)
        sr = 48000
    n = min(len(x), W)
    x = x[:n] * np.hanning(n)
    S = np.abs(np.fft.rfft(x, W * 2))
    freqs = np.fft.rfftfreq(W * 2, 1 / sr)
    Sdb = 20 * np.log10(S + 1e-12)
    f0 = f0_of(x, sr)
    peaks, valleys = [], []
    k = 1
    while k * f0 < 4000.0:
        fk = k * f0
        if fk < 200:
            k += 1
            continue
        sel = (freqs > fk - 40) & (freqs < fk + 40)
        if sel.sum():
            peaks.append(float(Sdb[sel].max()))
        half = f0 / 2 - 25
        if half > 15:
            lo, hi = fk + 25, fk + half
            sel = (freqs > lo) & (freqs < hi)
            if sel.sum():
                valleys.append(float(Sdb[sel].max()))
        k += 1
    if len(peaks) < 5 or len(valleys) < 4:
        return None, f0, len(peaks)
    return float(np.mean(peaks) - np.mean(valleys)), f0, len(peaks)


print(f"{'signal':<26} {'f0 Hz':>7} {'valley depth dB':>16} {'harmonics':>10}")
for label, (path, tmid) in REF.items():
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    if tmid is not None:
        a = int(tmid * sr) - int(0.02 * sr)
        y = y[max(0, a):max(0, a) + int(0.04 * sr)]
    else:
        mid = len(y) // 2
        y = y[mid - int(0.02 * sr):mid + int(0.02 * sr)]
    d, f0, nh = valley_depth(y, sr)
    d = f"{d:.1f}" if d is not None else "n/a"
    print(f"{label:<26} {f0:7.1f} {d:>16} {nh:>10}")
