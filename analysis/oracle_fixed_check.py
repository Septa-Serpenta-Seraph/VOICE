#!/usr/bin/env python3
"""Re-run every ASR verdict from today with the oracle fixed (16 kHz, not slow motion).

The bug: when faster-whisper is handed a numpy array it assumes 16 kHz, and every render today
is 48 kHz, so the oracle was hearing every clip three times too slow. Every "nothing" and every
hallucination loop today was measured on slow-motion audio.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from render_plan import Style, build_plan, SR  # noqa: E402
import prosody_poststage as pp  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
OUT = "/mnt/data/oracle_fixed"
os.makedirs(OUT, exist_ok=True)

# freshly render the moon sentence with today's code
moon = pp.render_plan_v3(build_plan("This is the moon.", style=Style(seed=42)), genome)
sf.write(f"{OUT}/moon.wav", (np.clip(moon, -1, 1) * 32767).astype(np.int16), SR)

CASES = [
    ("moon (fresh)", f"{OUT}/moon.wav", "This is the moon."),
    ("my sentence, today", "/mnt/data/nar-fixed/line.wav", "the moon is up and I am here with you"),
    ("my sentence, gate off", "/mnt/data/nar-gate/gate_off.wav", "the moon is up and I am here with you"),
    ("my sentence, before aperiodicity fix", "/mnt/data/nar-recal4/recal/line.wav",
     "the moon is up and I am here with you"),
    ("my sentence, before recalibration", "/mnt/data/nar-recal4/base/line.wav",
     "the moon is up and I am here with you"),
    ("carrier heed", "/mnt/data/nar-fixed/hvd_heed.wav", "heed"),
    ("carrier who'd", "/mnt/data/nar-fixed/hvd_whod.wav", "who'd"),
    ("CONTROL azelma", "/mnt/data/azelma_line.wav", "the moon is up and I am here with you"),
    ("CONTROL human heed", "/mnt/data/hillenbrand/audio/w01iy.wav", "heed"),
]


def wer(target, heard):
    t = target.lower().split()
    h = heard.lower().replace(".", "").replace(",", "").split()
    if not t:
        return 1.0
    d = np.zeros((len(t) + 1, len(h) + 1))
    d[:, 0] = np.arange(len(t) + 1)
    d[0, :] = np.arange(len(h) + 1)
    for i in range(1, len(t) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1,
                          d[i - 1, j - 1] + (t[i - 1] != h[j - 1]))
    return d[len(t), len(h)] / len(t)


for mname in ("base", "small"):
    model = WhisperModel(mname, device="cpu", compute_type="int8")
    print(f"\n===== oracle: {mname} (16 kHz, correctly resampled) =====")
    for label, path, target in CASES:
        if not os.path.exists(path):
            print(f"  {label:<38} (missing)")
            continue
        y, sr = sf.read(path)
        if y.ndim > 1:
            y = y.mean(1)
        if sr != 16000:
            y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
        segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
        heard = " ".join(s.text.strip() for s in segs).strip()
        w = wer(target, heard)
        print(f"  {label:<38} WER {w:5.2f}  heard: {heard[:64]!r}")
