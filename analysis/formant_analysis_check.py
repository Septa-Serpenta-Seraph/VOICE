"""Which formant analysis is handing the plant its trajectories?

Copy-synthesis v2/v3 drive Narusya's formant plant with parselmouth's Burg
tracks. A spectral-peak cross-check on the eight natural hVd words shows the
tracked F1 sitting near 1000 Hz for every vowel and F2 barely moving — the
vowel space has collapsed in the ANALYSIS, before the plant is involved. That
would make the whole syllabic deficit a property of the input, not the voice.

This script puts three estimators side by side on the same recordings:

  1. parselmouth Berg-as-configured (5 formants, 5.5 kHz ceiling, 25 ms window)
  2. LPC via Levinson-Durbin (order 16, pre-emphasis 0.97, 25 ms Hamming),
     roots inside the unit circle -> frequency and bandwidth
  3. plain spectral peaks (150 Hz-smoothed mean magnitude spectrum)

and scores each against textbook F1/F2 ranges for hVd. A method that cannot
recover the vowel space from clean recordings cannot be used to judge a
synthesizer.

Usage: python3 formant_analysis_check.py
"""
import os, sys
import numpy as np
import soundfile as sf
import librosa
from scipy.signal import lfilter, find_peaks

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import copy_synth_v3 as v3

SR = 48000
NAT = v3.NAT_DIR
WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
# adult-speaker textbook ranges: (F1 lo, F1 hi, F2 lo, F2 hi)
EXPECT = {
    'heed': (250, 380, 2050, 2700), 'hid': (300, 480, 1650, 2300),
    'head': (480, 720, 1450, 1950), 'had': (600, 850, 1050, 1550),
    'hood': (300, 480, 750, 1250), 'hud': (520, 780, 1050, 1550),
    'hod': (520, 820, 750, 1250), 'whod': (300, 480, 750, 1250),
}


def load(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        sr = SR
    return y, sr


def lpc_formants_frame(frame, order=12, sr=8000):
    """Roots of the LPC polynomial -> (freq, bandwidth) for the poles in band."""
    r = np.correlate(frame, frame, mode='full')[len(frame) - 1:]
    if r[0] <= 0:
        return []
    r = r / r[0]
    a = np.zeros(order + 1)
    a[0] = 1.0
    e = r[0]
    for i in range(1, order + 1):
        k = -(r[i] + np.dot(a[1:i], r[i - 1:0:-1])) / e
        anew = a.copy()
        anew[i] = k
        anew[1:i] = a[1:i] + k * a[1:i][::-1]
        a = anew
        e *= (1 - k * k)
        if e <= 0:
            break
    roots = np.roots(a)
    roots = roots[np.imag(roots) > 0]
    out = []
    for z in roots:
        if abs(z) >= 1.0:
            continue
        f = np.angle(z) * sr / (2 * np.pi)
        bw = -sr / np.pi * np.log(abs(z))
        if 90 < f < 0.45 * sr and 20 < bw < 800:
            out.append((f, bw))
    return sorted(out)


def lpc_track(y, sr, order=12, win_ms=25, preemph=0.97, ana_sr=8000):
    """LPC formant tracks on an 8 kHz analysis copy.

    Order 12 over an 8 kHz band is the classic formant setting; running a
    low-order model over the full 48 kHz band has too little resolution below
    1.5 kHz to separate F1 from F2, which a known-answer test caught.
    """
    if sr != ana_sr:
        y = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=ana_sr)
        y = y.astype(np.float64)
        sr = ana_sr
    yp = lfilter([1.0, -preemph], [1.0], y)
    win = int(win_ms * sr / 1000)
    hop = int(0.005 * sr)
    allf = []
    for i in range(0, len(yp) - win, hop):
        fr = yp[i:i + win] * np.hanning(win)
        if np.sqrt(np.mean(fr ** 2)) < np.sqrt(np.mean(yp ** 2)) * 0.3:
            continue
        fs = lpc_formants_frame(fr, order, sr)
        if len(fs) >= 2:
            allf.append([f for f, _ in fs[:4]])
    if not allf:
        return []
    n = min(len(x) for x in allf)
    arr = np.array([x[:n] for x in allf])
    return [float(np.median(arr[:, k])) for k in range(n)]


def spectral_peaks(y, sr):
    win = int(0.025 * sr)
    hop = int(0.005 * sr)
    frames = [y[i:i + win] * np.hanning(win) for i in range(0, len(y) - win, hop)]
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    keep = [f for f, r in zip(frames, rms) if r > rms.max() * 0.316]
    mag = np.mean([np.abs(np.fft.rfft(f, 4096)) for f in keep], axis=0)
    freqs = np.fft.rfftfreq(4096, 1 / sr)
    step = freqs[1] - freqs[0]
    db = 20 * np.log10(mag + 1e-12)
    k = max(1, int(150 / step))
    db = np.convolve(db, np.ones(k) / k, mode='same')
    peaks, props = find_peaks(db, prominence=2.0, distance=int(150 / step))
    return [float(f) for f, p in zip(freqs[peaks], props['prominences']) if 200 < f < 4200]


def verdict(vals, lo, hi):
    return 'ok' if vals and lo <= vals[0] <= hi else 'OFF'


rows = []
print('[known-answer test: LPC on a pulse train through F=700/1200/2500/3400]')
from frame_renderer import resonator_coeffs


def synthetic_known_answer():
    n = int(0.5 * SR)
    src = np.zeros(n)
    src[::int(SR / 200.0)] = 1.0
    y = src
    for f, bw in ((700.0, 80.0), (1200.0, 100.0), (2500.0, 150.0), (3400.0, 200.0)):
        b, a = resonator_coeffs(f, bw, SR)
        y = lfilter(b, a, y)
    y = lfilter([1.0, -0.97], [1.0], y)
    y = y / np.max(np.abs(y))
    return lpc_track(y, SR)


print('  recovered:', [round(x) for x in synthetic_known_answer()],
      ' expected ≈ [700, 1200, 2500, 3400]')

print(f"\n{'word':6s} {'parselmouth F1/F2':>19s} {'LPC F1/F2':>15s} {'peaks (first 4)':>26s}  textbook")
for w in WORDS:
    y, sr = load(os.path.join(NAT, f'nat_{w}.wav'))
    _, source, ftr, btr, _ = v3.build_drive(os.path.join(NAT, f'nat_{w}.wav'))
    mid = len(source) // 2
    pm = (float(ftr[0][mid]), float(ftr[1][mid]))
    lpc = lpc_track(y, sr)
    pk = spectral_peaks(y, sr)
    lo, hi, lo2, hi2 = EXPECT[w]
    print(f"{w:6s} {pm[0]:6.0f}/{pm[1]:6.0f} {verdict(pm, lo, hi):>3s}   "
          f"{(lpc[0] if lpc else 0):6.0f}/{(lpc[1] if len(lpc) > 1 else 0):6.0f} "
          f"{verdict(lpc, lo, hi):>3s}   "
          f"{' '.join(f'{c:5.0f}' for c in pk[:4]):>26s}   "
          f"{lo}-{hi}/{lo2}-{hi2}")
    rows.append((w, pm, lpc, pk))

print('\n[vowel-space spread: std of F1 and F2 across the eight words]')
for name, idx in (('parselmouth', 1), ('LPC', 2)):
    f1 = np.array([r[idx][0] for r in rows])
    f2 = np.array([r[idx][1] for r in rows])
    print(f'  {name:13s} F1 {f1.min():4.0f}-{f1.max():4.0f} (std {f1.std():5.1f})   '
          f'F2 {f2.min():4.0f}-{f2.max():4.0f} (std {f2.std():5.1f})')
txt_f1 = np.array([np.mean(EXPECT[w][:2]) for w in WORDS])
txt_f2 = np.array([np.mean(EXPECT[w][2:]) for w in WORDS])
print(f'  {"textbook":13s} F1 {txt_f1.min():4.0f}-{txt_f1.max():4.0f} (std {txt_f1.std():5.1f})   '
      f'F2 {txt_f2.min():4.0f}-{txt_f2.max():4.0f} (std {txt_f2.std():5.1f})')
for name, idx in (('parselmouth', 1), ('LPC', 2)):
    f1 = np.array([r[idx][0] for r in rows])
    f2 = np.array([r[idx][1] for r in rows])
    c1 = np.corrcoef(f1, txt_f1)[0, 1]
    c2 = np.corrcoef(f2, txt_f2)[0, 1]
    print(f'  {name:13s} correlation with textbook: F1 r={c1:+.2f}  F2 r={c2:+.2f}')
