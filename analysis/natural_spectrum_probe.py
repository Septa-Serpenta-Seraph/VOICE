#!/usr/bin/env python3
"""LPC-free check of the hVd reference recordings.

parselmouth's Burg tracker reports F1 near 1100 Hz for every hVd vowel,
including /i/ in "heed", whose textbook F1 is 250-380. Five tracker settings did
not fix it. Before blaming the tracker, measure the recordings themselves with no
all-pole model at all: average magnitude spectrum over the nucleus, smooth it,
and find the lowest two spectral peaks.
"""
import numpy as np
import librosa
import soundfile as sf

WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
TEXT = {'heed': (300, 2300), 'hid': (400, 2000), 'head': (600, 1700),
        'had': (700, 1300), 'hood': (350, 900), 'hud': (650, 1200),
        'hod': (600, 900), 'whod': (350, 900)}


def peaks(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
        sr = 16000
    y = y / (np.max(np.abs(y)) + 1e-12)
    # middle 60% of the file, where the vowel lives
    a, b = int(0.2 * len(y)), int(0.8 * len(y))
    seg = y[a:b]
    S = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    freqs = np.fft.rfftfreq(len(seg), 1 / sr)
    # cepstral smoothing of the log spectrum (envelope, no poles)
    logS = np.log(S + 1e-12)
    ceps = np.fft.irfft(logS)
    ceps[40:] = 0
    ceps[1:40] *= 0.5
    env = np.fft.rfft(ceps).real
    band = (freqs > 150) & (freqs < 3500)
    f, e = freqs[band], env[band]
    idx = [i for i in range(1, len(e) - 1) if e[i] > e[i - 1] and e[i] >= e[i + 1]]
    idx = sorted(idx, key=lambda i: e[i], reverse=True)[:8]
    idx = sorted(idx, key=lambda i: f[i])
    return [(round(float(f[i])), round(float(e[i] - e.max()), 1)) for i in idx]


for w in WORDS:
    p = f'/mnt/data/nar-r17/nat_{w}.wav'
    pk = peaks(p)
    low = [x for x in pk if x[0] < 1200][:2]
    print(f'{w:6s} textbook F1/F2 {TEXT[w][0]:4d}/{TEXT[w][1]:4d}   spectral peaks {pk}')
