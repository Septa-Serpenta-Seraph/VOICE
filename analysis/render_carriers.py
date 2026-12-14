#!/usr/bin/env python3
"""Render the eight hVd carriers with a CHOSEN copy of the analysis code.

The shipped carriers (Nov 19, /mnt/data/nar-r17/wavs/hvd_*.wav) came from the analysis copy at
/mnt/data/nar-r17/voice (commit 5caa7ec). The current repo renders different audio from the
same genome. This isolates the code rather than the grid.

Usage: render_carriers.py <analysis_dir> <outdir> [genome.yaml]
"""
import os
import sys

import numpy as np
import yaml
from scipy.io import wavfile

ANALYSIS = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2])
GENOME = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else os.path.normpath(
    os.path.join(ANALYSIS, "..", "genome", "voice_genome.yaml"))
sys.path.insert(0, ANALYSIS)

from render_plan import Style, build_plan, SR as SYNTH_SR  # noqa: E402
from prosody_poststage import render_plan_v3  # noqa: E402

genome = yaml.safe_load(open(GENOME))
WORDS = ["heed", "hid", "head", "had", "hod", "hud", "hood", "whod"]
os.makedirs(OUT, exist_ok=True)
print(f"analysis: {ANALYSIS}\ngenome:   {GENOME}\nwrite sr: {SYNTH_SR}")
for w in WORDS:
    a = render_plan_v3(build_plan(w, style=Style(seed=42)), genome)
    wavfile.write(os.path.join(OUT, f"hvd_{w}.wav"), SYNTH_SR,
                  (np.clip(a, -1, 1) * 32767).astype(np.int16))
a = render_plan_v3(build_plan("the moon is up and I am here with you", style=Style(seed=42)), genome)
wavfile.write(os.path.join(OUT, "line.wav"), SYNTH_SR, (np.clip(a, -1, 1) * 32767).astype(np.int16))
print(f"rendered 8 carriers + line -> {OUT}")
