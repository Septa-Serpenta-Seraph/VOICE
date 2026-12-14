#!/usr/bin/env python3
"""Does running speech realize the formants the plan asks for?

Isolated carriers measure fine now. Adora's ear says a whole sentence is "an aaaah". So compare
the plan's per-vowel targets against the formants actually present in the rendered audio, at
each vowel's midpoint. If the trajectory is flat, that is the mechanical cause.
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from render_plan import Style, build_plan  # noqa: E402
from tracker_v5_final import env_peaks  # noqa: E402

SR16 = 16000
LINE = "the moon is up and I am here with you"
WAV = sys.argv[1] if len(sys.argv) > 1 else "/mnt/data/nar-fixed/line.wav"

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = build_plan(LINE, style=Style(seed=42))

print("plan segments:")
for s in plan.segments:
    if s.kind in ("vowel", "diphthong"):
        t = s.targets or {}
        print(f"   {s.kind:<10} {getattr(s, 'phone', None)!r:<6} {s.t0:.3f}-{s.t1:.3f}  "
              f"F1 {t.get('F1')}  F2 {t.get('F2')}  F3 {t.get('F3')}"
              + (f"  onset {s.onset} offset {s.offset}" if s.kind == "diphthong" else ""))

y, sr = sf.read(WAV)
if y.ndim > 1:
    y = y.mean(1)
y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)
y = y / (np.max(np.abs(y)) + 1e-12)

win, hop = 400, 80
frames = librosa.util.frame(y, frame_length=win, hop_length=hop).T
rms = np.array([np.sqrt(np.mean(f ** 2)) for f in frames])
times = np.arange(len(frames)) * hop / SR16

print(f"\nmeasured formants in {os.path.basename(WAV)} (vowel segments only):")
print(f"{'phone':<7} {'t':>6} {'plan F1/F2':>14} {'measured F1/F2/F3':>22}  {'level':>6}")
for s in plan.segments:
    if s.kind not in ("vowel", "diphthong"):
        continue
    t_mid = 0.5 * (s.t0 + s.t1)
    idx = int(np.argmin(np.abs(times - t_mid)))
    lo, hi = max(0, idx - 3), min(len(frames), idx + 4)
    cand = [env_peaks(f, 14) for f in frames[lo:hi]]
    cand = [c for c in cand if c]
    if not cand:
        print(f"{getattr(s, 'phone', '?'):<7} {t_mid:6.3f}  unmeasurable")
        continue
    a = np.array(cand)
    med = tuple(float(np.median(a[:, i])) for i in range(3))
    t = s.targets or {}
    plan_f1 = t.get("F1")
    plan_f2 = t.get("F2")
    lvl = float(np.sqrt(np.mean(frames[idx] ** 2)))
    print(f"{getattr(s, 'phone', '?'):<7} {t_mid:6.3f} {str(plan_f1) + '/' + str(plan_f2):>14} "
          f"{med[0]:>8.0f}/{med[1]:.0f}/{med[2]:.0f}      {lvl:6.3f}")
