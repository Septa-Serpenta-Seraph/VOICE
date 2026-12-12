#!/usr/bin/env python3
"""Does the tracker that PASSED the known-answer test also behave on naturals?

formant_known_answer.py found that librosa LPC (order 14, 16 kHz, steady-state
median over the voiced nucleus) recovers the genome's designed F1/F2/F3 to 5.8%
mean error across 12 synthesized vowels, while every all-pole-to-cepstral-
envelope variant collapsed its poles at the band ceiling. Since the plant is
currently driven by parselmouth Burg formants, and those were measured hundreds
of Hz off on front vowels, this runs the same LPC tracker on the eight hVd
naturals and prints F1/F2/F3 beside the textbook ranges used by
formant_track_check.py.
"""
import numpy as np
import soundfile as sf
import librosa

SR = 16000
NAT = '/mnt/data/nar-r17'
EXPECT = {  # F1 range, F2 range, from formant_track_check.py
    'heed': (250, 350, 2100, 2600), 'hid': (300, 450, 1700, 2200),
    'head': (500, 700, 1500, 1900), 'had': (600, 800, 1100, 1500),
    'hood': (300, 450, 800, 1200), 'hud': (550, 750, 1100, 1500),
    'hod': (550, 800, 800, 1200), 'whod': (300, 450, 800, 1200),
}


def lpc_formants(path, order=14, nfft=512, hop=128):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    y = y / (np.max(np.abs(y)) + 1e-12)
    frames = librosa.util.frame(y, frame_length=nfft, hop_length=hop).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
    loud = frames[rms > rms.max() * 0.316]
    est = []
    for fr in loud:
        w = fr * np.hamming(len(fr))
        try:
            coef = librosa.lpc(w, order=order)
        except Exception:
            continue
        roots = np.roots(coef)
        roots = roots[np.imag(roots) >= 0]
        ang = np.arctan2(np.imag(roots), np.real(roots))
        freqs = ang / (2 * np.pi) * SR
        bws = -0.5 * (SR / np.pi) * np.log(np.abs(roots) + 1e-12)
        sel = (freqs > 90) & (freqs < 4800) & (bws < 800)
        fs = np.sort(freqs[sel])
        if len(fs) >= 3:
            est.append(fs[:3])
    if not est:
        return None, None, 0
    arr = np.array(est)
    med = [float(np.median(arr[:, k])) for k in range(3)]
    # IQR as a stability readout (wide spread = the track is unstable, suspect)
    spread = [float(np.subtract(*np.percentile(arr[:, k], [75, 25]))) for k in range(3)]
    return med, spread, len(est)


print(f"{'word':6s} {'F1':>5s} {'F2':>5s} {'F3':>5s}   spread(F1,F2)   textbook F1/F2        verdict")
okc = 0
for w, (lo1, hi1, lo2, hi2) in EXPECT.items():
    med, spread, n = lpc_formants(f'{NAT}/nat_{w}.wav')
    if med is None:
        print(f'{w:6s}  -- no frames --')
        continue
    f1, f2, f3 = med
    s1, s2, s3 = spread
    ok1 = lo1 <= f1 <= hi1
    ok2 = lo2 <= f2 <= hi2
    okc += int(ok1) + int(ok2)
    print(f'{w:6s} {f1:5.0f} {f2:5.0f} {f3:5.0f}   ({s1:4.0f},{s2:4.0f})      '
          f'{lo1}-{hi1}/{lo2}-{hi2}   {"ok" if ok1 else "OFF"}/{"ok" if ok2 else "OFF"}')
print(f'\nin-range: {okc}/16 (F1 and F2 over 8 words)')
