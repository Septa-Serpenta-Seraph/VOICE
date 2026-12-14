#!/usr/bin/env python3
"""What does "hand over the mouth" measure as?

Adora can now understand the lines but still hears the voice being covered and uncovered. Her
ear has been right about the texture twice already, so measure it properly this time: a
smoothed envelope (>=10 glottal periods, not 5 ms), the depth and rate of its dips, and the
modulation spectrum. Control: azelma on the same sentence, which no ear calls choppy.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf

CASES = {
    "azelma (control, understood easily)": "/mnt/data/azelma_line.wav",
    "synth 'the moon is up and I am here with you'": "/mnt/data/nar-fixed/line.wav",
    "synth 'This is the moon.'": "/mnt/data/oracle_fixed/moon.wav",
    "synth 'Good night.'": "/mnt/data/phrase_sweep/Good_night.wav",
    "synth 'See you soon.'": "/mnt/data/phrase_sweep2/See_you_soon.wav",
    "human woman (Hillenbrand heed)": "/mnt/data/hillenbrand/audio/w01iy.wav",
}
WIN_MS, HOP_MS = 50, 5


def envelope_stats(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    if sr != 16000:
        y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
        sr = 16000
    y = y / (np.max(np.abs(y)) + 1e-12)
    win, hop = int(WIN_MS * sr / 1000), int(HOP_MS * sr / 1000)
    n = 1 + (len(y) - win) // hop
    env = np.array([np.sqrt(np.mean(y[i * hop:i * hop + win] ** 2)) for i in range(n)])
    db = 20 * np.log10(env + 1e-9)
    med = float(np.median(db))
    rel = db - med
    # a "hole" is a sustained drop below -15 dB relative to the median, longer than 30 ms
    holes, i = [], 0
    while i < len(rel):
        if rel[i] < -15:
            j = i
            while j < len(rel) and rel[j] < -15:
                j += 1
            holes.append(round((j - i) * HOP_MS / 1000, 3))
            i = j
        else:
            i += 1
    # modulation spectrum of the envelope (1-25 Hz)
    spec = np.abs(np.fft.rfft(rel - rel.mean()))
    freqs = np.fft.rfftfreq(len(rel), HOP_MS / 1000)
    def band(lo, hi):
        m = (freqs >= lo) & (freqs < hi)
        return float(np.sum(spec[m] ** 2))
    tot = band(0.5, 25) + 1e-12
    return {
        "dur": len(y) / sr, "median_db": med, "p10": float(np.percentile(db, 10)),
        "min": float(db.min()), "holes": holes,
        "hole_frac": round(sum(holes) / (len(y) / sr), 3) if holes else 0.0,
        "mod_1_4": round(band(1, 4) / tot, 3), "mod_4_10": round(band(4, 10) / tot, 3),
        "mod_10_20": round(band(10, 20) / tot, 3),
    }


print(f"{'clip':<46} {'dur':>5} {'p10':>7} {'min':>7} {'#holes':>7} {'hole%':>6} "
      f"{'1-4Hz':>6} {'4-10':>6} {'10-20':>6}")
for label, path in CASES.items():
    if not os.path.exists(path):
        print(f"{label:<46} (missing)")
        continue
    s = envelope_stats(path)
    print(f"{label:<46} {s['dur']:5.2f} {s['p10']:7.1f} {s['min']:7.1f} "
          f"{len(s['holes']):7d} {100*s['hole_frac']:6.1f} {s['mod_1_4']:6.3f} "
          f"{s['mod_4_10']:6.3f} {s['mod_10_20']:6.3f}")
print("\nholes = sustained drops >15 dB below the clip median, longer than 30 ms")
print("mod_* = share of envelope-modulation energy in that band (1-25 Hz)")
