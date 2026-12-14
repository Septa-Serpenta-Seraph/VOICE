#!/usr/bin/env python3
"""Control for listen_asr.py: does this pipeline hear ANYTHING?

If a human recording and the pocket clone both transcribe but my synth does not, the empty
result is a fact about my synth. Without this control the empty result is just an unvalidated
instrument, which is the mistake this project keeps making.
"""
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

model = WhisperModel("base", device="cpu", compute_type="int8")

FILES = {
    "human woman, heed (Hillenbrand)": "/mnt/data/hillenbrand/audio/w01iy.wav",
    "human woman, head": "/mnt/data/hillenbrand/audio/w01eh.wav",
    "pocket clone render, heed": "/mnt/data/refcheck/heed_1.wav",
    "my synth, heed (shipped)": "/mnt/data/nar-r17/wavs/hvd_heed.wav",
    "my synth, line (recal)": "/mnt/data/nar-recal4/recal/line.wav",
    "white noise (negative control)": None,
}


def hear(y, sr):
    if y.ndim > 1:
        y = y.mean(1)
    segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
    return " ".join(s.text for s in segs).strip()


for label, p in FILES.items():
    if p is None:
        y = (np.random.default_rng(0).standard_normal(48000) * 0.1).astype("float32")
    else:
        y, _ = sf.read(p)
    print(f"{label:<34} -> {hear(y, None)!r}")
