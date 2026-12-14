#!/usr/bin/env python3
"""Which aperiodicity band is eating the speech?

Removing the whole layer turns an unrecognisable sentence into "I'm not gonna lie." So isolate
the three bands it mixes: raven_grain (-57 dB), sibilance (0.07 dB shelf), breathiness (-30 dB
broadband). The render never passes genome targets, so it uses these hardcoded ones.
"""
import os
import sys

import numpy as np
import soundfile as sf
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan  # noqa: E402

LINE = "the moon is up and I am here with you"
OUT = "/mnt/data/nar-appbands"
os.makedirs(OUT, exist_ok=True)
OFF = -120.0
BANDSETS = {
    "all_defaults": {"raven_grain": {"band": (1000, 3000), "level_db": -57.0},
                     "sibilance": {"band": (5000, 9000), "shelf_db": 0.07},
                     "breathiness": {"band": (0, 16000), "level_db": -30.0}},
    "raven_only": {"raven_grain": {"band": (1000, 3000), "level_db": -57.0},
                   "sibilance": {"band": (5000, 9000), "shelf_db": OFF},
                   "breathiness": {"band": (0, 16000), "level_db": OFF}},
    "sibilance_only": {"raven_grain": {"band": (1000, 3000), "level_db": OFF},
                       "sibilance": {"band": (5000, 9000), "shelf_db": 0.07},
                       "breathiness": {"band": (0, 16000), "level_db": OFF}},
    "breath_only": {"raven_grain": {"band": (1000, 3000), "level_db": OFF},
                    "sibilance": {"band": (5000, 9000), "shelf_db": OFF},
                    "breathiness": {"band": (0, 16000), "level_db": -30.0}},
    "genome_values": {"raven_grain": {"band": (1000, 3000), "level_db": -57.0},
                      "sibilance": {"band": (5000, 9000), "shelf_db": 0.07},
                      "breathiness": {"band": (0, 16000), "level_db": OFF}},
}

genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
plan = build_plan(LINE, style=Style(seed=42))
real = pp.aperiodicity_with_voicing

for tag, targets in BANDSETS.items():
    pp.aperiodicity_with_voicing = (
        lambda signal, voicing_mask, sr=pp.SR, t=targets, seed=42:
        real(signal, voicing_mask, sr=sr, targets=t, seed=seed))
    out = pp.render_plan_v3(plan, genome)
    sf.write(f"{OUT}/{tag}.wav", (np.clip(out, -1, 1) * 32767).astype(np.int16), pp.SR)
pp.aperiodicity_with_voicing = real


def dips(a, thresh_db=12.0):
    env = np.abs(a)
    win = int(0.005 * pp.SR)
    env = np.convolve(env, np.ones(win) / win, mode="same")
    db = 20 * np.log10(env + 1e-9)
    peak = db.max()
    n = i = 0
    while i < len(db):
        if db[i] < peak - thresh_db:
            n += 1
            while i < len(db) and db[i] < peak - thresh_db:
                i += 1
        else:
            i += 1
    return n


from faster_whisper import WhisperModel  # noqa: E402
model = WhisperModel("base", device="cpu", compute_type="int8")
print(f"expected: {LINE!r}\n")
print(f"{'variant':<18} {'rms':>7} {'dips>12dB':>10}  heard")
for tag in BANDSETS:
    y, sr = sf.read(f"{OUT}/{tag}.wav")
    segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
    heard = " ".join(s.text for s in segs).strip()
    print(f"{tag:<18} {float(np.sqrt(np.mean(y**2))):7.4f} {dips(y):>10}  {heard!r}")
