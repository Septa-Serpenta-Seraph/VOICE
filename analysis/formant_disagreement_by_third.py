"""Where do the two formant analyses disagree, and is it where round 25 said the
cost lives?

Round 25 (cost_localisation.py) put the render-vs-natural residual at
onset 4.81 / middle 8.65 / offset (smallest). If the analysis handed the plant
the wrong formants, the disagreement between estimators should be largest in
the same third. That is a falsifiable prediction, so measure it.

Compares, per word and per third of the syllable:
  parselmouth Burg (the tracks that drive the plant)  vs  LPC order 12 @ 8 kHz
"""
import os, sys
import numpy as np
import librosa
from scipy.signal import lfilter

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import copy_synth_v3 as v3
import formant_analysis_check as fac

SR = 48000
WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']


def lpc_frames(y, sr, order=12, ana_sr=8000):
    y = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=ana_sr).astype(np.float64)
    yp = lfilter([1.0, -0.97], [1.0], y)
    win = int(0.025 * ana_sr)
    hop = int(0.005 * ana_sr)
    times, f1, f2 = [], [], []
    for i in range(0, len(yp) - win, hop):
        fr = yp[i:i + win] * np.hanning(win)
        if np.sqrt(np.mean(fr ** 2)) < np.sqrt(np.mean(yp ** 2)) * 0.3:
            continue
        fs = fac.lpc_formants_frame(fr, order, ana_sr)
        if len(fs) < 2:
            continue
        times.append((i + win / 2) / ana_sr)
        f1.append(fs[0][0]); f2.append(fs[1][0])
    return np.array(times), np.array(f1), np.array(f2)


print(f"{'word':6s} {'third':8s} {'pm F1/F2':>12s} {'lpc F1/F2':>12s}   dF1   dF2")
agg = {'onset': [], 'middle': [], 'offset': []}
for w in WORDS:
    path = f'{v3.NAT_DIR}/nat_{w}.wav'
    y, sr = fac.load(path)
    dur = len(y) / sr
    _, source, ftr, btr, _ = v3.build_drive(path)
    tl, l1, l2 = lpc_frames(y, sr)
    if len(times := tl) < 6:
        print(f'{w}: too few voiced frames')
        continue
    thirds = {'onset': (0.0, 0.33), 'middle': (0.33, 0.67), 'offset': (0.67, 1.0)}
    for name, (a, b) in thirds.items():
        sel = (tl >= a * dur) & (tl < b * dur)
        if sel.sum() < 2:
            continue
        tmid = np.mean(tl[sel])
        i = int(tmid * SR)
        pm1, pm2 = float(ftr[0][i]), float(ftr[1][i])
        lp1, lp2 = float(np.median(l1[sel])), float(np.median(l2[sel]))
        agg[name].append((abs(pm1 - lp1), abs(pm2 - lp2)))
        print(f'{w:6s} {name:8s} {pm1:5.0f}/{pm2:5.0f} {lp1:6.0f}/{lp2:5.0f}   '
              f'{pm1-lp1:+5.0f} {pm2-lp2:+5.0f}')

print('\n[mean absolute disagreement by third]')
for k, v in agg.items():
    if v:
        arr = np.array(v)
        print(f'  {k:8s} F1 {arr[:,0].mean():5.0f} Hz   F2 {arr[:,1].mean():5.0f} Hz   '
              f'(n={len(v)})')
