#!/usr/bin/env python3
"""Is my TIMING the gap? Compare my plan's word spans with an intelligible render's.

Round 16/17 showed timing bugs were the only thing that ever moved Gate 1, so if an intelligible
voice says the same sentence with materially different word/syllable durations, borrowing that
timing is the next structural fix — not another parameter.
"""
import sys

import librosa
import numpy as np
import soundfile as sf

sys.path.insert(0, "/home/adora/narusya-voice/analysis")
from render_plan import Style, build_plan  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

TEXT = "the moon is up and I am here with you"
plan = build_plan(TEXT, style=Style(seed=42))

print("my plan (word spans):")
mine = []
for wi in range(len(plan.words)):
    segs = [s for s in plan.segments if s.word == wi]
    if segs:
        t0 = min(s.t0 for s in segs)
        t1 = max(s.t1 for s in segs)
        text = plan.words[wi]
        mine.append((str(text), t0, t1))
        print(f"   {mine[-1][0]:<12} {t0:5.3f}-{t1:5.3f}  ({t1 - t0:5.3f} s)")
print(f"   total {max(m[2] for m in mine):.3f} s")

model = WhisperModel("base", device="cpu", compute_type="int8")
y, sr = sf.read("/mnt/data/azelma_line.wav")
if y.ndim > 1:
    y = y.mean(1)
y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
segs, _ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en",
                           word_timestamps=True)
az = []
print("\nazelma (intelligible) word spans:")
for s in segs:
    for w in (s.words or []):
        az.append((w.word.strip().lower(), w.start, w.end))
        print(f"   {az[-1][0]:<12} {w.start:5.3f}-{w.end:5.3f}  ({w.end - w.start:5.3f} s)")

print("\nper-word duration: mine vs azelma")
for (mw, t0, t1), (aw, a0, a1) in zip(mine, az):
    print(f"   {t1 - t0:5.3f} s   vs {a1 - a0:5.3f} s    {mw:<12} / {aw}")

if az:
    print(f"\nazelma total {az[-1][2]:.3f} s vs my plan {mine[-1][2]:.3f} s")
    ratio = np.mean([(a1 - a0) / max(t1 - t0, 1e-6) for (_, t0, t1), (_, a0, a1) in zip(mine, az)])
    print(f"mean per-word duration ratio (azelma / mine): {ratio:.2f}")
