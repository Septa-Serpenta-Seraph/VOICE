#!/usr/bin/env python3
"""Can the plant be driven by a fitted envelope instead of a formant tracker?

The tracker fails its known-answer test (F1 440 for a designed 300 Hz). The
alternative I proposed is to stop asking a tracker for formants and instead fit
resonators directly to the smoothed spectral envelope, which is what the plant
consumes anyway.

This validates that fitter on a known answer first: the genome's i.wav was
rendered with F1/F2/F3 = 300/2350/3420, so a fitter that cannot recover those
cannot be trusted on the hVd recordings. Then it runs the same fitter on the
eight naturals.

Model: log|H(f)| = sum_k 10*log10( 1 / ((1-(f/Fk)^2)^2 + (f/(Fk*Bk))^2 ) ), four
poles, fitted by least squares over 150-4000 Hz against a cepstrally smoothed
spectrum of the vowel nucleus.
"""
import numpy as np
import soundfile as sf
import librosa
from scipy.optimize import least_squares

GENOME_I = (300, 2350, 3420)
HVD = {'heed': (300, 2300, 3000), 'hid': (400, 2000, 2600), 'head': (600, 1700, 2450),
       'had': (700, 1300, 2400), 'hood': (350, 900, 2350), 'hud': (650, 1200, 2400),
       'hod': (600, 900, 2350), 'whod': (350, 900, 2350)}


def envelope(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000); sr = 16000
    y = y / (np.max(np.abs(y)) + 1e-12)
    a, b = int(0.2 * len(y)), int(0.8 * len(y))
    seg = y[a:b] * np.hanning(b - a)
    n = 8192
    S = np.abs(np.fft.rfft(seg, n)) + 1e-12
    f = np.fft.rfftfreq(n, 1 / sr)
    logS = np.log(S)
    ceps = np.fft.irfft(logS)
    keep = 30
    ceps[keep:-keep] = 0
    env = np.fft.rfft(ceps).real
    return f, env


def model(params, f):
    out = np.zeros_like(f)
    for k in range(4):
        F = params[2 * k]; B = params[2 * k + 1]
        r = (1 - (f / F) ** 2) ** 2 + (f / (F * B)) ** 2
        out += -10 * np.log10(r + 1e-12)
    return out


def fit(path, init):
    f, env = envelope(path)
    band = (f > 150) & (f < 4000)
    fb, eb = f[band], env[band]
    eb = eb - eb.mean()
    p0 = []
    for i, F in enumerate(list(init) + [4500]):
        p0 += [F, 0.12]
    lb = []
    ub = []
    for i in range(4):
        lb += [150, 0.02]; ub += [4800, 0.9]
    res = least_squares(lambda p: model(p, fb) - eb * 4.343, p0, bounds=(lb, ub), max_nfev=400)
    p = res.x
    rms = float(np.sqrt(np.mean((model(p, fb) - eb * 4.343) ** 2)))
    return [(round(float(p[2 * k])), round(float(p[2 * k + 1] * 1000)) ) for k in range(3)], rms


print('=== known answer: genome i.wav, designed F1/F2/F3 =', GENOME_I, '===')
peaks, rms = fit('/home/adora/narusya-voice/renders/phase1_synthetic/i.wav', GENOME_I)
print(f'  fitted (F Hz, BW mHz): {peaks}   residual {rms:.1f} dB')

print('\n=== hVd naturals ===')
for w, txt in HVD.items():
    peaks, rms = fit(f'/mnt/data/nar-r17/nat_{w}.wav', txt)
    print(f'  {w:6s} textbook {txt}  fitted {peaks}  residual {rms:.1f} dB')
