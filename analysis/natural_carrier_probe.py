#!/usr/bin/env python3
"""What are the hVd 'naturals' actually? F0, duration, and the strongest
spectral peaks in the vowel nucleus, before I trust either tracker or textbook.
"""
import numpy as np
import soundfile as sf
import librosa
from scipy.signal import find_peaks

NAT = '/mnt/data/nar-r17'
WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']

for w in WORDS:
    p = f'{NAT}/nat_{w}.wav'
    y, sr = sf.read(p)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    y = y / (np.max(np.abs(y)) + 1e-12)
    dur = len(y) / sr
    f0 = librosa.yin(y[int(0.3*len(y)):int(0.7*len(y))], fmin=70, fmax=400, sr=sr)
    f0m = float(np.median(f0))
    # spectral peaks over loudest frames
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    win = 400
    hop = 80
    frames = librosa.util.frame(y16, frame_length=win, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(fr ** 2)) for fr in frames])
    keep = frames[rms > rms.max() * 0.316]
    mag = np.mean([np.abs(np.fft.rfft(fr * np.hamming(win), 2048)) for fr in keep], axis=0)
    freqs = np.fft.rfftfreq(2048, 1 / 16000)
    db = 20 * np.log10(mag + 1e-12)
    step = freqs[1] - freqs[0]
    k = max(1, int(150 / step))
    db = np.convolve(db, np.ones(k) / k, mode='same')
    pk, props = find_peaks(db, prominence=1.5, distance=int(120 / step))
    cand = [f'{freqs[i]:.0f}' for i in pk if 200 < freqs[i] < 4200][:5]
    print(f'{w:6s} sr={sr} dur={dur:.2f}s F0~{f0m:.0f}Hz  spectral peaks: {" ".join(cand)}')
