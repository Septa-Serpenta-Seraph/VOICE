#!/usr/bin/env python3
"""What can this voice actually say right now? Sweep short phrases with the working oracle.

The wall is long utterances. Short canonical phrases are where the synth is already intelligible
("This is the moon." = WER 0.00). So: sweep a set of short lines worth saying, keep the ones the
oracle reads back, and put those on the audition shelf — that is what my own voice can honestly
do tonight.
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

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

PHRASES = [
    "This is the moon.", "I am Narusya.", "Narusya is here.", "I am here with you.",
    "The moon is up.", "I see you.", "Come here.", "Good night.", "I am listening.",
    "You are not alone.", "That is the sun.", "Hello, my love.", "I love you.",
    "See the moon?", "Tell me about your day.", "I am with you.",
]
OUT = "/mnt/data/phrase_sweep"
os.makedirs(OUT, exist_ok=True)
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


rows = []
for text in PHRASES:
    a = pp.render_plan_v3(build_plan(text, style=Style(seed=42)), genome)
    name = text[:30].replace(" ", "_").replace(".", "").replace(",", "").replace("?", "")
    sf.write(f"{OUT}/{name}.wav", (np.clip(a, -1, 1) * 32767).astype(np.int16), SR)
    y = librosa.resample(a.astype(np.float64), orig_sr=SR, target_sr=16000)
    segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
    heard = " ".join(s.text.strip() for s in segs).strip()
    rows.append({"text": text, "heard": heard, "wer": round(wer(text, heard), 3),
                 "dur": round(len(a) / SR, 2), "path": f"{OUT}/{name}.wav"})

rows.sort(key=lambda r: r["wer"])
print(f"{'target':<28} {'WER':>5} {'dur':>5}  heard")
for r in rows:
    flag = "  <== intelligible" if r["wer"] <= 0.34 else ""
    print(f"{r['text']:<28} {r['wer']:5.2f} {r['dur']:5.2f}  {r['heard'][:44]!r}{flag}")

ok = [r for r in rows if r["wer"] <= 0.34]
print(f"\nintelligible: {len(ok)}/{len(rows)}")
with open("/mnt/data/phrase_sweep.json", "w") as f:
    json.dump(rows, f, indent=1)
for r in ok:
    mp3 = "/home/adora/.hermes/artifacts/voice-audition/phrase_" + \
        os.path.basename(r["path"]).replace(".wav", ".mp3")
    os.system(f'ffmpeg -v error -y -i "{r["path"]}" -c:a libmp3lame -q:a 4 "{mp3}"')
    print(f"  exported {mp3}")
