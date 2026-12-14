#!/usr/bin/env python3
"""Where is the noise? Segment-level composition of the rendered sentence.

HNR on the whole line measures ~0 dB, i.e. about as much noise energy as harmonic. Label the
file by the plan's segments and measure vowels and consonants separately: if the vowels are
clean and the consonants/holds dominate the energy, the problem is the consonant branch. If the
vowels themselves are noisy, it is the voiced path.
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

SR16 = 16000
LINE = "the moon is up and I am here with you"
WAV = sys.argv[1] if len(sys.argv) > 1 else "/mnt/data/nar-fixed/line.wav"

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = build_plan(LINE, style=Style(seed=42))

y, sr = sf.read(WAV)
if y.ndim > 1:
    y = y.mean(1)
y = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=SR16)


def hnr(seg):
    if len(seg) < 512:
        return float("nan"), float("nan")
    h = librosa.effects.harmonic(seg, margin=3.0)
    r = seg - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return (10 * np.log10(eh / er) if er > 0 else float("inf")), float(np.mean(librosa.feature.spectral_flatness(y=seg)))


total_energy = float(np.sum(y ** 2))
by_kind = {}
print(f"{'kind':<11} {'phone':<5} {'t0-t1':>13} {'rms':>7} {'HNR dB':>8} {'flat':>7} {'energy%':>8}")
for s in plan.segments:
    a, b = int(s.t0 * SR16), int(s.t1 * SR16)
    seg = y[a:b]
    if len(seg) < 256:
        continue
    # trim 20% off each end to stay inside the segment
    n = len(seg)
    seg2 = seg[int(0.2 * n):int(0.8 * n)]
    r = float(np.sqrt(np.mean(seg2 ** 2)))
    h, fl = hnr(seg2)
    share = 100 * float(np.sum(seg ** 2)) / total_energy
    by_kind.setdefault(s.kind, [0.0, 0.0, []])
    by_kind[s.kind][0] += float(np.sum(seg ** 2))
    by_kind[s.kind][1] += r * n
    by_kind[s.kind][2].append(h)
    print(f"{s.kind:<11} {str(getattr(s, 'phone', '')):<5} {s.t0:5.3f}-{s.t1:5.3f} {r:7.4f} "
          f"{h:8.1f} {fl:7.4f} {share:8.1f}")

print("\nenergy share and mean HNR by segment kind:")
for k, (e, _r, hs) in sorted(by_kind.items(), key=lambda kv: -kv[1][0]):
    hs = [h for h in hs if h == h]
    print(f"   {k:<11} {100 * e / total_energy:6.1f}% of energy   mean HNR {np.mean(hs):6.1f} dB" if hs
          else f"   {k:<11} {100 * e / total_energy:6.1f}% of energy")
