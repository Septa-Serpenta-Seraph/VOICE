#!/usr/bin/env python3
"""Recalibrate the vowel grid against 48 real women, then render the same carriers twice.

Why: the genome's `vowel_grid` says "starting points for ear-tuning, NOT measurements", and
the measured synth carriers sit below the human band on F2 in all eight vowels (190-470 Hz)
and on F1 in six. F2 carries the front/back cue, so the synth's vowels are systematically
backer and more central than any real talker's.

This renders the eight hVd carriers twice — once from the shipped grid, once from a grid whose
F1 and F2 are set to the measured medians of the 48 women (F3 untouched: it is identity, and
it already measures inside the band).

Usage: recalibrate_vowels.py [outdir]
"""
import csv
import os
import sys

import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.expanduser("~/narusya-voice")
sys.path.insert(0, os.path.join(ROOT, "analysis"))

from render_plan import Style, build_plan  # noqa: E402
from prosody_poststage import render_plan_v3  # noqa: E402

GENOME = os.path.join(ROOT, "genome", "voice_genome.yaml")
BANDS = os.path.join(ROOT, "data", "hillenbrand_bands_v5.csv")

# hVd word -> genome vowel_grid key
WORD_VOWEL = {"heed": "i", "hid": "ɪ", "head": "ɛ", "had": "æ",
              "hod": "ɑ", "hud": "ʌ", "hood": "ʊ", "whod": "u"}


def women_bands():
    out = {}
    for r in csv.DictReader(open(BANDS)):
        if r["group"] != "women":
            continue
        out[r["word"]] = {"F1": float(r["F1_med"]), "F2": float(r["F2_med"]), "F3": float(r["F3_med"]),
                          "F1_lo": float(r["F1_p10"]), "F1_hi": float(r["F1_p90"]),
                          "F2_lo": float(r["F2_p10"]), "F2_hi": float(r["F2_p90"]), "n": int(r["n"])}
    return out


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "/mnt/data/nar-recal"
    os.makedirs(os.path.join(outdir, "orig"), exist_ok=True)
    os.makedirs(os.path.join(outdir, "recal"), exist_ok=True)

    genome = yaml.safe_load(open(GENOME))
    grid = genome["vowel_grid"]
    bands = women_bands()

    print(f"{'word':<6} {'vowel':<6} {'F1 grid':>8} {'F1 women':>9} {'dF1':>6}   "
          f"{'F2 grid':>8} {'F2 women':>9} {'dF2':>6}")
    new_grid = {k: list(v) for k, v in grid.items() if isinstance(v, list)}
    for word, vp in WORD_VOWEL.items():
        b = bands[word]
        old = list(grid[vp])
        new = [b["F1"], b["F2"], old[2]]
        new_grid[vp] = new
        print(f"{word:<6} {vp:<6} {old[0]:8.0f} {b['F1']:9.0f} {b['F1']-old[0]:+6.0f}   "
              f"{old[1]:8.0f} {b['F2']:9.0f} {b['F2']-old[1]:+6.0f}")

    from scipy.io import wavfile
    from render_plan import SR as SYNTH_SR

    for tag, g in (("orig", grid), ("recal", new_grid)):
        gen = dict(genome)
        gen["vowel_grid"] = g
        for word in WORD_VOWEL:
            a = render_plan_v3(build_plan(word, style=Style(seed=42)), gen)
            p = os.path.join(outdir, tag, f"hvd_{word}.wav")
            # SYNTH_SR, not a guess: writing 48 kHz samples into a 24 kHz header halves every
            # formant on playback and invents defects that are not in the audio.
            wavfile.write(p, SYNTH_SR, (np.clip(a, -1, 1) * 32767).astype(np.int16))
        print(f"rendered 8 carriers -> {outdir}/{tag}/")

    # a spoken line through each grid, so the change can be heard and not only measured
    for tag, g in (("orig", grid), ("recal", new_grid)):
        gen = dict(genome)
        gen["vowel_grid"] = g
        a = render_plan_v3(build_plan("the moon is up and I am here with you", style=Style(seed=42)), gen)
        p = os.path.join(outdir, f"line_{tag}.wav")
        wavfile.write(p, SYNTH_SR, (np.clip(a, -1, 1) * 32767).astype(np.int16))
        print(f"rendered line_{tag}.wav ({len(a)/24000:.2f} s)")

    yaml.safe_dump({"vowel_grid_recalibrated": new_grid},
                   open(os.path.join(outdir, "vowel_grid_recalibrated.yaml"), "w"), sort_keys=False)
    print(f"grid written to {outdir}/vowel_grid_recalibrated.yaml")


if __name__ == "__main__":
    main()
