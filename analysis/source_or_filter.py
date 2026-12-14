#!/usr/bin/env python3
"""Is the noise in the SOURCE or in the filtering?

Generate the glottal source for 0.3 s two ways and measure harmonicity of the source alone:
  a) the plan path's per-frame calls (240-sample frames, carried phase_state, one rng)
  b) phase1's continuous, oversampled make_source
The LF pulse train should be highly periodic in both. If (a) is noisy, the per-frame source loop
is the noise; if (a) is clean, the noise comes from how the frames are filtered.
"""
import os
import sys

import librosa
import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import frame_renderer as fr  # noqa: E402
import phase1_synth as p1  # noqa: E402

SR = 48000
DUR = 0.3
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
rd = genome["source"]["rd"]["default"]
f0 = 190.0


def hnr(x, sr=SR):
    x = x / (np.max(np.abs(x)) + 1e-12)
    h = librosa.effects.harmonic(x, margin=3.0)
    r = x - h
    eh, er = float(np.mean(h ** 2)), float(np.mean(r ** 2))
    return 10 * np.log10(eh / er) if er > 0 else float("inf")


# (a) per-frame, the plan path's way
n = int(DUR * SR)
rng = np.random.default_rng(42)
state = {}
parts = []
for start in range(0, n, fr.FRAME_SAMPLES):
    ln = min(fr.FRAME_SAMPLES, n - start)
    out, state = fr.lf_source_frame(f0, rd, ln, state, SR, 0.7, rng)
    parts.append(out)
src_frames = np.concatenate(parts)

# (a2) same, but with oversampling forced off, to isolate its effect
fr._oversampling_factor.cached = 1
rng2 = np.random.default_rng(42)
state2 = {}
parts2 = []
for start in range(0, n, fr.FRAME_SAMPLES):
    ln = min(fr.FRAME_SAMPLES, n - start)
    out, state2 = fr.lf_source_frame(f0, rd, ln, state2, SR, 0.7, rng2)
    parts2.append(out)
src_noos = np.concatenate(parts2)
fr._oversampling_factor.cached = None

# (b) phase1 continuous oversampled
src_cont = p1.make_source(genome, f0, DUR, "lf", np.random.default_rng(42))[:n]

print(f"{'source':<34} {'rms':>7} {'HNR dB':>8} {'periodicity':>12}")
for label, s in (("per-frame (osf=4)", src_frames), ("per-frame (osf=1)", src_noos),
                 ("phase1 continuous (osf=4)", src_cont)):
    ac = librosa.autocorrelate(s - s.mean(), max_size=int(SR / 100))
    per = float(ac[int(SR / f0)] / (ac[0] + 1e-12))
    print(f"{label:<34} {float(np.sqrt(np.mean(s**2))):7.4f} {hnr(s):8.1f} {per:12.3f}")
