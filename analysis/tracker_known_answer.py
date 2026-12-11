#!/usr/bin/env python3
"""Is the tracker or the recording at fault? Known-answer test.

The genome's own synthetic vowels have known F1 by construction: the renderer
was told to place F1 at a specific frequency, so a tracker that reads them back
correctly is trustworthy, and any hVd reading that disagrees with both the
textbook value and the render is a property of the recording.

Runs parselmouth over genome vowel renders (known F1/F2) and reports what it
recovers for several tracker settings.
"""
import glob
import numpy as np
import parselmouth
from parselmouth.praat import call
import soundfile as sf

CANDIDATES = sorted(glob.glob('/home/adora/narusya-voice/renders/phase1_synthetic/*.wav'))[:20]
SETTINGS = [(5, 5500, 0.025), (5, 5000, 0.025), (5, 4000, 0.025), (5, 5500, 0.040)]


def read(path, nform, ceiling, win):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    snd = parselmouth.Sound(y.astype(float), sr)
    form = call(snd, 'To Formant (burg)', 0.005, nform, ceiling, win, 50.0)
    nf = form.get_number_of_frames()
    F = np.zeros((nf, 3))
    for i in range(nf):
        t = form.get_time_from_frame_number(i + 1)
        for k in range(3):
            try:
                v = form.get_value_at_time(k + 1, t)
                F[i, k] = v if (v is not None and np.isfinite(v)) else 0.0
            except Exception:
                F[i, k] = 0.0
    keep = F[:, 0] > 0
    if not keep.any():
        return None
    return [round(float(np.median(F[keep, k]))) for k in range(3)]


print('files:', len(CANDIDATES))
for st in SETTINGS:
    print(f'\n--- nform {st[0]} ceiling {st[1]} window {st[2]*1000:.0f} ms ---')
    for p in CANDIDATES[:8]:
        r = read(p, *st)
        print(f'  {p.split("/")[-1]:28s} F1/F2/F3 {r}')
