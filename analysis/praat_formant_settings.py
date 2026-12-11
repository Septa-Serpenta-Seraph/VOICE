"""Is the plant being driven by a mis-configured formant tracker?

parselmouth's Burg tracks as used by copy_synth_v2 (`To Formant (burg)`, 5
formants, 5.5 kHz ceiling, 25 ms window) put F1 near 500-1000 Hz for every
hVd vowel and F2 in a narrow 1.8-2.6 kHz band. Independent estimators disagree
by 300-700 Hz on F2, which is wider than the distance between the vowels being
classified.

Before blaming the plant, sweep the tracker's own settings and see whether any
setting recovers the textbook vowel space from the same recordings.

Usage: python3 praat_formant_settings.py
"""
import sys
import numpy as np
import parselmouth
from parselmouth.praat import call

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import formant_analysis_check as fac

WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
EXPECT = fac.EXPECT
SETTINGS = [
    (5, 5500, 0.025, 50.0),   # v2/v3 as configured
    (4, 4000, 0.025, 50.0),
    (5, 4000, 0.025, 50.0),
    (4, 5000, 0.025, 50.0),
    (5, 5500, 0.040, 50.0),   # longer window: steadier, less harmonic-locking
]


def tracks(path, nform, ceiling, win, preemph=50.0):
    y, sr = fac.load(path)
    snd = parselmouth.Sound(y, sr)
    form = call(snd, 'To Formant (burg)', 0.005, nform, ceiling, win, preemph)
    nf = form.get_number_of_frames()
    F = np.zeros((nf, 2))
    for i in range(nf):
        t = form.get_time_from_frame_number(i + 1)
        for k in range(2):
            try:
                v = form.get_value_at_time(k + 1, t)
                F[i, k] = v if (v is not None and np.isfinite(v)) else 0.0
            except Exception:
                F[i, k] = 0.0
    keep = (F[:, 0] > 0) & (F[:, 1] > 0)
    if not keep.any():
        return 0.0, 0.0
    return float(np.median(F[keep, 0])), float(np.median(F[keep, 1]))


txt_f1 = np.array([np.mean(EXPECT[w][:2]) for w in WORDS])
txt_f2 = np.array([np.mean(EXPECT[w][2:]) for w in WORDS])

for st in SETTINGS:
    f1, f2, inr = [], [], 0
    print(f'\n[nform {st[0]}, ceiling {st[1]}, window {st[2]*1000:.0f} ms]')
    for w in WORDS:
        a, b = tracks(f'{fac.NAT}/nat_{w}.wav', *st)
        f1.append(a); f2.append(b)
        lo, hi, lo2, hi2 = EXPECT[w]
        ok = (lo <= a <= hi) and (lo2 <= b <= hi2)
        inr += ok
        print(f'  {w:6s} F1 {a:5.0f} ({lo}-{hi}) {"ok" if lo <= a <= hi else "OFF":>3s}   '
              f'F2 {b:5.0f} ({lo2}-{hi2}) {"ok" if lo2 <= b <= hi2 else "OFF"}')
    f1 = np.array(f1); f2 = np.array(f2)
    c1 = np.corrcoef(f1, txt_f1)[0, 1]
    c2 = np.corrcoef(f2, txt_f2)[0, 1]
    print(f'  in-range words {inr}/8   F1 std {f1.std():5.0f} (textbook {txt_f1.std():.0f})   '
          f'F2 std {f2.std():5.0f} (textbook {txt_f2.std():.0f})   '
          f'r(F1) {c1:+.2f}  r(F2) {c2:+.2f}')
