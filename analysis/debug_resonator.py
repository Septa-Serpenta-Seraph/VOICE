#!/usr/bin/env python3
"""Is the prosody_poststage resonator primitive itself correct?

The formant TRACK for /i/ carries F2 2350 Hz through the whole steady state (verified in
debug_tracks.py), yet the rendered audio measures F2 ~1540 Hz. So test the primitive on its
own: push an impulse train through one resonator and see where the spectrum actually peaks.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from prosody_poststage import _resonator_coeffs  # noqa: E402
from scipy.signal import lfilter  # noqa: E402

SR = 48000
TARGETS = [("F1 (i)", 300, 80), ("F2 (i)", 2350, 100), ("F3 (i)", 3420, 120), ("F4", 3100, 150),
           ("F2 (a)", 1529, 100), ("F2 (u)", 1095, 100)]


def peak_of(freq, bw, secs=0.5, f0=190.0):
    n = int(secs * SR)
    src = np.zeros(n)
    period = SR / f0
    t = 0.0
    while t < n:
        src[int(t)] = 1.0
        t += period
    b, a = _resonator_coeffs(freq, bw, SR)
    y = lfilter(b, a, src)
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    fr = np.fft.rfftfreq(len(y), 1 / SR)
    band = (fr > 150) & (fr < 5000)
    pk = fr[band][np.argmax(spec[band])]
    return pk, float(np.max(spec[band]))


print(f"{'formant':<10} {'target Hz':>10} {'measured peak':>14} {'error %':>9} {'peak gain':>10}")
for name, f, bw in TARGETS:
    pk, g = peak_of(f, bw)
    print(f"{name:<10} {f:>10} {pk:>14.0f} {100*(pk-f)/f:>8.1f}% {g:>10.2f}")
