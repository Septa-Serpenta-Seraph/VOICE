#!/usr/bin/env python3
"""F0 estimator known-answer test.

Generate pulse trains with EXACTLY known F0 (plus a second, independent construction:
the same F0 rendered by a simple two-formant source-filter, i.e. closer to a vowel),
then ask each estimator to recover it. A ruler that cannot pass this does not get to
judge anything downstream.
"""
import numpy as np
import soundfile as sf
import librosa

SR = 24000
TARGETS = [90.0, 130.0, 170.0, 220.0]


def pulse_train(f0, secs=1.0, sr=SR, jitter=0.0, seed=0):
    """Impulse train with optional jitter; returns the impulse series (no filtering)."""
    rng = np.random.default_rng(seed)
    n = int(secs * sr)
    x = np.zeros(n)
    t = 0.0
    while t < secs:
        i = int(t * sr)
        if i < n:
            x[i] = 1.0
        period = 1.0 / f0
        if jitter:
            period *= 1.0 + jitter * rng.standard_normal()
        t += period
    return x


def voiced_kind(f0, secs=1.0, sr=SR):
    """Impulse train through two resonators (a crude /ɑ/-ish vowel), i.e. a real waveform."""
    x = pulse_train(f0, secs, sr)
    y = x.copy()
    for (fr, bw) in ((730, 90), (1090, 110), (2440, 140)):
        r = np.exp(-np.pi * bw / sr)
        th = 2 * np.pi * fr / sr
        a1, a2 = -2 * r * np.cos(th), r * r
        out = np.zeros_like(y)
        for i in range(2, len(y)):
            out[i] = y[i] - a1 * out[i - 1] - a2 * out[i - 2]
        y = out
    y = y / (np.max(np.abs(y)) + 1e-12)
    return y


def autocorr_f0(x, sr=SR, win=0.04, hop=0.01, fmin=70, fmax=400):
    n, h = int(win * sr), int(hop * sr)
    lo, hi = int(sr / fmax), int(sr / fmin)
    out = []
    for start in range(0, max(0, len(x) - n), h):
        fr = x[start:start + n]
        if np.sqrt(np.mean(fr ** 2)) < 0.01:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, mode="full")[n - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        seg = ac[lo:hi]
        k = int(np.argmax(seg)) + lo
        if ac[k] > 0.3:
            out.append(sr / k)
    return np.array(out)


def yin_f0(x, sr=SR):
    f0 = librosa.yin(x, fmin=70, fmax=400, sr=sr)
    f0 = f0[np.isfinite(f0) & (f0 > 0)]
    return np.array(f0)


print("construction   target   YIN med   err%    AC med   err%   octave-err frames (YIN / AC)")
names = ["impulse", "vowel-ish"]
for kind, gen in (("impulse", pulse_train), ("vowel-ish", voiced_kind)):
    for ti in TARGETS:
        x = gen(ti)
        if x.ndim > 1:
            x = x.mean(1)
        y, a = yin_f0(x), autocorr_f0(x)
        if not len(y) or not len(a):
            print(f"{kind:<12} {ti:6.1f}   no frames detected")
            continue
        ym, am = float(np.median(y)), float(np.median(a))
        y_err = 100 * (ym - ti) / ti
        a_err = 100 * (am - ti) / ti
        oct_y = float(np.mean(np.abs(np.round(np.log2(y / ti))) > 0.1) * 100)
        oct_a = float(np.mean(np.abs(np.round(np.log2(a / ti))) > 0.1) * 100)
        print(f"{kind:<12} {ti:6.1f} {ym:9.1f} {y_err:+7.1f} {am:9.1f} {a_err:+7.1f}   {oct_y:5.1f}% / {oct_a:5.1f}%")

# store the test signals for reuse
import os
os.makedirs("/mnt/data/f0_ka", exist_ok=True)
for kind, gen in (("impulse", pulse_train), ("vowel", voiced_kind)):
    for ti in TARGETS:
        sf.write(f"/mnt/data/f0_ka/{kind}_{int(ti)}.wav", gen(ti).astype(np.float32), SR)
print("\nsignals written to /mnt/data/f0_ka/")
