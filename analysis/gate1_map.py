#!/usr/bin/env python3
"""Map the wall: which golden sentences work, which break, and where the errors sit.

Working oracle (16 kHz resample), so the numbers mean something. Renders every golden sentence
plus held-out ones, transcribes, aligns word by word, and prints where each failure starts.
"""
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

GOLDEN = [
    "This is the moon.", "She sees the sun.", "What time is it?", "Is this the moon?",
    "The cat sat on the mat.", "The quick brown fox jumps over the lazy dog.",
    "Dr. Smith has 3 patients today.", "Narusya speaks with Zarza.",
    "Hello, world! How are you?", "I record the record.",
]
HELD_OUT = [
    "the moon is up and I am here with you",
    "I am Narusya. This is my own voice.",
    "Come sit with me and tell me about your day",
]
OUT = "/mnt/data/gate1_map"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))


def clean(s):
    return s.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "").split()


def wer(t, h):
    t, h = clean(t), clean(h)
    d = np.zeros((len(t) + 1, len(h) + 1))
    d[:, 0] = np.arange(len(t) + 1)
    d[0, :] = np.arange(len(h) + 1)
    for i in range(1, len(t) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (t[i - 1] != h[j - 1]))
    return (d[len(t), len(h)] / max(1, len(t))), d


def align_words(target, heard):
    """Mark each target word as hit or missed, in order, by greedy unique matching."""
    t, h = clean(target), clean(heard)
    marks = []
    used = [False] * len(h)
    for w in t:
        hit = False
        for j, hw in enumerate(h):
            if not used[j] and hw == w:
                used[j] = True
                hit = True
                break
        marks.append((w, hit))
    return marks


model = WhisperModel("base", device="cpu", compute_type="int8")
print(f"{'sentence':<46} {'dur':>5} {'WER':>5}  words ok")
rows = []
for text in GOLDEN + HELD_OUT:
    a = pp.render_plan_v3(build_plan(text, style=Style(seed=42)), genome)
    p = f"{OUT}/{text[:28].replace(' ', '_').replace('.', '')}.wav"
    sf.write(p, (np.clip(a, -1, 1) * 32767).astype(np.int16), SR)
    y = librosa.resample(a.astype(np.float64), orig_sr=SR, target_sr=16000)
    segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
    heard = " ".join(s.text.strip() for s in segs).strip()
    w, _ = wer(text, heard)
    marks = align_words(text, heard)
    ok = sum(1 for _, m in marks if m)
    tag = "GOLD" if text in GOLDEN else "HELD"
    rows.append((tag, text, w, ok, len(marks), heard))
    print(f"{tag} {text[:42]:<42} {len(a)/SR:5.2f} {w:5.2f}  {ok}/{len(marks)}  heard: {heard[:40]!r}")

gold = [r for r in rows if r[0] == "GOLD"]
held = [r for r in rows if r[0] == "HELD"]
print(f"\nGate 1 golden: {sum(1 for r in gold if r[2] <= 0.34)}/{len(gold)} intelligible "
      f"(WER <= 0.34); mean WER {np.mean([r[2] for r in gold]):.2f}")
print(f"held-out:      {sum(1 for r in held if r[2] <= 0.34)}/{len(held)}; "
      f"mean WER {np.mean([r[2] for r in held]):.2f}")
print("\nword-hit rate by sentence length:")
for r in sorted(rows, key=lambda r: r[4]):
    print(f"   {r[4]:2d} words  {r[3]}/{r[4]} ok  {r[2]:.2f} WER  {r[1][:40]}")
