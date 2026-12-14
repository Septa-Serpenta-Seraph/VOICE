#!/usr/bin/env python3
"""Lever grid with a working oracle: re-test what the broken metric rejected.

The project's own log says: aspiration was "tested and rejected" on band-energy fraction, and an
F1 gain grid was rejected on WER — both through the oracle that was reading 48 kHz arrays as
16 kHz. Re-run those levers with the oracle fixed, judged on Gate 1 WER plus a compact probe of
sentences that were intelligible before, so a lever cannot win by breaking what worked.

Appends one line per config to /mnt/data/lever_grid.jsonl (survives a timeout).
"""
import json
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import frame_renderer as fr  # noqa: E402
import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

SENTENCES = [
    "This is the moon.", "She sees the sun.", "Is this the moon?", "The cat sat on the mat.",
    "I record the record.", "Hello, world! How are you?", "I am Narusya. This is my own voice.",
    "the moon is up and I am here with you",
]
LOG = "/mnt/data/lever_grid.jsonl"
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
model = WhisperModel("base", device="cpu", compute_type="int8")


def clean(s):
    return s.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "").split()


def wer(t, h):
    t, h = clean(t), clean(h)
    d = np.zeros((len(t) + 1, len(h) + 1))
    d[:, 0] = np.arange(len(t) + 1)
    d[0, :] = np.arange(len(h) + 1)
    for i in range(1, len(t) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1,
                          d[i - 1, j - 1] + (t[i - 1] != h[j - 1]))
    return d[len(t), len(h)] / max(1, len(t))


def run(tag, overrides=None, aspiration_db=None):
    fr._aspiration_level.cached = aspiration_db
    scores, details = [], []
    for text in SENTENCES:
        a = pp.render_plan_v3(build_plan(text, style=Style(seed=42)), genome, overrides=overrides)
        y = librosa.resample(a.astype(np.float64), orig_sr=SR, target_sr=16000)
        segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
        heard = " ".join(s.text.strip() for s in segs).strip()
        w = wer(text, heard)
        scores.append(w)
        details.append({"text": text, "wer": round(w, 3), "heard": heard[:70]})
    fr._aspiration_level.cached = None
    ok = sum(1 for w in scores if w <= 0.34)
    mean = float(np.mean(scores))
    rec = {"config": tag, "intelligible": ok, "n": len(scores), "mean_wer": round(mean, 3),
           "details": details}
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"{tag:<26} {ok}/{len(scores)} intelligible   mean WER {mean:.3f}")
    return rec


if __name__ == "__main__":
    print("=== lever grid, fixed oracle (8 sentences) ===")
    run("as_is")
    run("aspiration_-25dB", aspiration_db=-25.0)
    run("aspiration_-35dB", aspiration_db=-35.0)
    run("f1_boost_+6dB", {"formant_gains": {"F1": 2.0}})
    run("f1_boost_+12dB", {"formant_gains": {"F1": 4.0}})
    run("f3f4_gain_1.2_1.5", {"formant_gains": {"F3": 1.2, "F4": 1.5}})
    run("f1_-6dB", {"formant_gains": {"F1": 0.5}})
    print(f"\nappended to {LOG}")
