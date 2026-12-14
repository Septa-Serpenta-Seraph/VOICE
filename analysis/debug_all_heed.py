#!/usr/bin/env python3
"""Same measurement, every /i/ render we have. Which ones actually lost F2?"""
import glob
import hashlib
import os
import sys

import librosa
import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
from tracker_v5_final import env_peaks  # noqa: E402

CANDIDATES = [
    "/mnt/data/debug_final_heed.wav",
    "/mnt/data/nar-recal2/orig/hvd_heed.wav",
    "/mnt/data/nar-recal2/recal/hvd_heed.wav",
    "/mnt/data/nar-recal3/old/hvd_heed.wav",
    "/mnt/data/nar-recal/orig/hvd_heed.wav",
    "/mnt/data/nar-recal/recal/hvd_heed.wav",
    "/mnt/data/nar-r17/wavs/hvd_heed.wav",
    "/mnt/data/nar-recal/sustained_i.wav",
]


def measure(path, t0=None, t1=None):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
    y = y / (np.max(np.abs(y)) + 1e-12)
    if t0 is not None:
        y = y[int(t0 * 16000):int(t1 * 16000)]
    fr = librosa.util.frame(y, frame_length=400, hop_length=80).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in fr])
    keep = fr[rms >= np.quantile(rms, 0.5)]
    out = [env_peaks(f, 14) for f in keep]
    out = [o for o in out if o]
    if not out:
        return None
    a = np.array(out)
    return tuple(round(float(np.median(a[:, i]))) for i in range(3))


print(f"{'file':<44} {'whole':>18} {'vowel 0.15-0.35':>18} {'md5':>10}")
for p in CANDIDATES:
    if not os.path.exists(p):
        print(f"{p:<44} (missing)")
        continue
    md5 = hashlib.md5(open(p, "rb").read()).hexdigest()[:8]
    a = measure(p)
    b = measure(p, 0.15, 0.35)
    print(f"{os.path.basename(os.path.dirname(p)) + '/' + os.path.basename(p):<44} "
          f"{str(a):>18} {str(b):>18} {md5:>10}")
