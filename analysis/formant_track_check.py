"""Independent check of the formant tracks the copy-synth test feeds the plant.

Round 25 blamed a global filter error in the plant. But the plant is driven by
parselmouth's Burg formants, and for front vowels those tracks can sit hundreds
of Hz off. This measures the tracks against spectral peaks in the natural
recordings themselves — a different instrument, so agreement is not a shared
assumption.

Method: average the magnitude spectrum over the voiced nucleus (frames within
10 dB of the loudest), smooth with a ~150 Hz window, locate prominent local
maxima, and print them beside the tracked F1/F2 and the textbook range.
"""
import os, sys
import numpy as np
import soundfile as sf
import librosa
from scipy.signal import find_peaks

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import copy_synth_v3 as v3

SR = 48000
NAT = v3.NAT_DIR
WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
EXPECT = {  # textbook F1/F2 ranges of hVd words (adult speaker, +/-)
    'heed': (250, 350, 2100, 2600), 'hid': (300, 450, 1700, 2200),
    'head': (500, 700, 1500, 1900), 'had': (600, 800, 1100, 1500),
    'hood': (300, 450, 800, 1200), 'hud': (550, 750, 1100, 1500),
    'hod': (550, 800, 800, 1200), 'whod': (300, 450, 800, 1200),
}


def spectral_formants(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        sr = SR
    win = int(0.025 * sr)
    hop = int(0.005 * sr)
    frames = [y[i:i + win] * np.hanning(win) for i in range(0, len(y) - win, hop)]
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    keep = [f for f, r in zip(frames, rms) if r > rms.max() * 0.316]
    mag = np.mean([np.abs(np.fft.rfft(f, 4096)) for f in keep], axis=0)
    freqs = np.fft.rfftfreq(4096, 1 / sr)
    db = 20 * np.log10(mag + 1e-12)
    step = freqs[1] - freqs[0]
    k = max(1, int(150 / step))
    db = np.convolve(db, np.ones(k) / k, mode='same')
    peaks, props = find_peaks(db, prominence=2.0, distance=int(150 / step))
    cand = [f for f, p in zip(freqs[peaks], props['prominences']) if 200 < f < 4200]
    return cand


print(f"{'word':6s} {'tracked F1/F2':>14s} {'spectral peaks':>36s}  textbook F1/F2")
for w in WORDS:
    y, source, ftr, btr, sr = v3.build_drive(os.path.join(NAT, f'nat_{w}.wav'))
    mid = len(source) // 2
    f1, f2 = float(ftr[0][mid]), float(ftr[1][mid])
    cand = spectral_formants(os.path.join(NAT, f'nat_{w}.wav'))
    lo, hi, lo2, hi2 = EXPECT[w]
    ok1 = 'ok' if lo <= f1 <= hi else 'OFF'
    ok2 = 'ok' if lo2 <= f2 <= hi2 else 'OFF'
    print(f"{w:6s} {f1:6.0f}/{f2:6.0f} {ok1:>3s}   "
          f"{' '.join(f'{c:5.0f}' for c in cand[:6]):>36s}   "
          f"{lo}-{hi}/{lo2}-{hi2} F2 {ok2}")
