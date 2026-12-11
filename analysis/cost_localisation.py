"""Where does the copy-synthesis cost live?

The renders are driven frame-by-frame from the natural's own trajectories, and
their durations match the naturals exactly (checked), so the two are time
aligned. That means the whole-syllable DTW cost can be decomposed without
alignment guesswork:

  d(t) = || E_render[t] - E_nat[t] ||

and that cost can be split into
  * a CONSTANT spectral tilt across the whole syllable (mean difference vector)
  * the RESIDUAL shape mismatch that varies over time

If most of the cost is tilt, the copy test is measuring a filter gain, not a
vowel. If the residual concentrates in the onset/coda thirds, the failure is in
the consonant margins, which is where the v2 diagnosis pointed.

Usage: python3 cost_localisation.py
"""
import os, sys
import numpy as np
import soundfile as sf
import librosa

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import copy_synth_v2 as cs


def logmel(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if np.max(np.abs(y)) > 0:
        y = y / np.max(np.abs(y))
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
    m = librosa.feature.melspectrogram(y=y, sr=16000, n_fft=512, hop_length=80,
                                       n_mels=26, fmax=5500)
    e = np.log(m + 1e-8)
    return (e - e.mean(axis=0, keepdims=True)).T   # frames x 26


def thirds(v):
    n = len(v)
    return [v[:n // 3], v[n // 3: 2 * n // 3], v[2 * n // 3:]]


rows = []
print(f"{'word':6s} {'raw d':>7s} {'tilt d':>7s} {'resid':>7s} "
      f"{'onset':>7s} {'mid':>7s} {'coda':>7s}  (residual by third)")
for w in cs.WORDS:
    nat = logmel(os.path.join(cs.NAT_DIR, f'nat_{w}.wav'))
    for prefix in ('v2',):
        p = os.path.join(cs.OUT, f'{prefix}_{w}.wav')
        if not os.path.exists(p):
            continue
        gen = logmel(p)
        n = min(len(nat), len(gen))
        A, B = nat[:n], gen[:n]
        d = np.linalg.norm(A - B, axis=1)
        tilt = (B - A).mean(axis=0)
        resid = np.linalg.norm((B - A) - tilt, axis=1)
        t = thirds(resid)
        rows.append((w, d.mean(), np.linalg.norm(tilt), resid.mean(),
                     np.mean(t[0]), np.mean(t[1]), np.mean(t[2])))
        print(f"{w:6s} {d.mean():7.3f} {np.linalg.norm(tilt):7.3f} {resid.mean():7.3f} "
              f"{np.mean(t[0]):7.3f} {np.mean(t[1]):7.3f} {np.mean(t[2]):7.3f}")

if rows:
    arr = np.array([[r[1], r[2], r[3], r[4], r[5], r[6]] for r in rows])
    print('\nmeans  raw %.3f  tilt %.3f  resid %.3f  onset %.3f  mid %.3f  coda %.3f'
          % tuple(arr.mean(axis=0)))
    share = 1 - (arr[:, 2].mean() / arr[:, 0].mean())
    print('fraction of per-frame cost that is NOT a constant tilt: %.2f' % share)
