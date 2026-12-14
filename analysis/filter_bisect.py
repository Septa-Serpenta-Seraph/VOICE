#!/usr/bin/env python3
"""Bisect the filter stage: which of the four suspects eats 11 dB of harmonicity?

Same clean source, one sustained /i/, filter variants. Reference: phase1's continuous
resonator bank on the same source = 20.4 dB HNR.
  as_is        per-frame coeffs + carried state + 4 resonators summed + radiation diff
  single_shot  one lfilter over the whole signal (no frame boundaries)
  no_diff      as_is without the radiation difference
  phase1_bw    as_is but bandwidths = 10% of formant frequency (phase1's rule)
  no_frames_no_diff  both changes at once
  no_resonator source + radiation only (no filtering at all)
"""
import os
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml
from scipy.signal import lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import frame_renderer as fr  # noqa: E402
import phase1_synth as p1  # noqa: E402
from frame_renderer import resonator_coeffs  # noqa: E402

SR = 48000
DUR = 0.6
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
F0 = 190.0
FORMANTS = {"F1": 438.0, "F2": 2766.0, "F3": 3420.0, "F4": 3100.0}
BW = {"F1": 80.0, "F2": 100.0, "F3": 120.0, "F4": 150.0}

n = int(DUR * SR)
rng = np.random.default_rng(42)
state = {}
parts = []
for start in range(0, n, fr.FRAME_SAMPLES):
    ln = min(fr.FRAME_SAMPLES, n - start)
    out, state = fr.lf_source_frame(F0, genome["source"]["rd"]["default"], ln, state, SR, 0.7, rng)
    parts.append(out)
source = np.concatenate(parts)[:n]


def hnr(x):
    x = x / (np.max(np.abs(x)) + 1e-12)
    h = librosa.effects.harmonic(x, margin=3.0)
    r = x - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return 10 * np.log10(eh / er) if er > 0 else float("inf")


def bank(src, bw_map, per_frame=True):
    out = np.zeros_like(src)
    state = {}
    if per_frame:
        for start in range(0, len(src), fr.FRAME_SAMPLES):
            end = min(start + fr.FRAME_SAMPLES, len(src))
            for name, f in FORMANTS.items():
                b, a = resonator_coeffs(f, bw_map[name], SR)
                zi = state.get(name, np.zeros(len(a) - 1))
                y, state[name] = lfilter(b, a, src[start:end], zi=zi)
                out[start:end] += y
    else:
        for name, f in FORMANTS.items():
            b, a = resonator_coeffs(f, bw_map[name], SR)
            out += lfilter(b, a, src)
    return out


res = {}
res["no_resonator"] = np.diff(source, prepend=source[0])
res["as_is"] = np.diff(bank(source, BW), prepend=0.0)
res["single_shot"] = np.diff(bank(source, BW, per_frame=False), prepend=0.0)
res["no_diff"] = bank(source, BW)
res["phase1_bw"] = np.diff(bank(source, {k: 0.1 * v for k, v in FORMANTS.items()}), prepend=0.0)
res["phase1_bw_no_diff"] = bank(source, {k: 0.1 * v for k, v in FORMANTS.items()})
res["phase1_reference"] = p1.synthesize_vowel(F0, FORMANTS, DUR, SR, source=source)

print(f"{'variant':<22} {'rms':>7} {'HNR dB':>8} {'flatness':>9}")
for k, x in res.items():
    x = x[:n]
    print(f"{k:<22} {float(np.sqrt(np.mean(x**2))):7.4f} {hnr(x):8.1f} "
          f"{float(np.mean(librosa.feature.spectral_flatness(y=x.astype(np.float64)))):9.4f}")

os.makedirs("/mnt/data/nar-bisect", exist_ok=True)
for k, x in res.items():
    sf.write(f"/mnt/data/nar-bisect/{k}.wav", (np.clip(x[:n], -1, 1) * 32767).astype(np.int16), SR)
print("\nwritten to /mnt/data/nar-bisect/")
