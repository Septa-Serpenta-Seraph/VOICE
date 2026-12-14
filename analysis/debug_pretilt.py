#!/usr/bin/env python3
"""Capture the plan-path signal before the post-stages and measure it.

Resonator requests include F2 2350 (53 frames), the primitive reproduces 2350, but the final
audio has no peak there. So capture the array right after the resonator bank and the radiation
difference, before tilt / sub-bass / aperiodicity, and measure both.
"""
import os
import sys

import numpy as np
import librosa
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan  # noqa: E402
from tracker_v5_final import env_peaks  # noqa: E402

captured = {}
real_tilt = pp.apply_fixed_tilt


def spy_tilt(x, sr=pp.SR):
    captured["pre_tilt"] = np.array(x)
    return real_tilt(x, sr)


pp.apply_fixed_tilt = spy_tilt
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
final = pp.render_plan_v3(build_plan("heed", style=Style(seed=42)), genome)
pp.apply_fixed_tilt = real_tilt

pre = captured.get("pre_tilt")
print(f"captured pre-tilt: {None if pre is None else len(pre)} samples; final: {len(final)}")


def measure(x, sr, t0, t1, label):
    y = librosa.resample(x.astype(np.float64), orig_sr=sr, target_sr=16000)
    y = y / (np.max(np.abs(y)) + 1e-12)
    a, b = int(t0 * 16000), int(t1 * 16000)
    seg = y[a:b] if b > a else y
    fr = librosa.util.frame(seg, frame_length=400, hop_length=80).T
    rms = np.array([np.sqrt(np.mean(f ** 2)) for f in fr])
    keep = fr[rms >= np.quantile(rms, 0.5)]
    out = [env_peaks(f, 14) for f in keep]
    out = [o for o in out if o]
    if not out:
        print(f"  {label}: unmeasurable")
        return
    arr = np.array(out)
    print(f"  {label}: F1 {np.median(arr[:,0]):.0f}  F2 {np.median(arr[:,1]):.0f}  "
          f"F3 {np.median(arr[:,2]):.0f}")


print("\nvowel window 0.15-0.35 s:")
if pre is not None:
    measure(pre, pp.SR, 0.15, 0.35, "pre-tilt (resonators + radiation)")
measure(final, pp.SR, 0.15, 0.35, "final audio           ")

for name, arr in (("pre-tilt", pre), ("final", final)):
    if arr is None:
        continue
    sf.write(f"/mnt/data/debug_{name}_heed.wav", (np.clip(arr, -1, 1) * 32767).astype(np.int16), pp.SR)
print("\nwrote /mnt/data/debug_pre-tilt_heed.wav and debug_final_heed.wav")
