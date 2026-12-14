#!/usr/bin/env python3
"""Apply or restore the measured-median vowel grid in the genome (F1/F2 only, F3 untouched).

Usage: grid_patch.py apply | restore
Targets come from data/hillenbrand_bands_v5.csv (women, medians).
"""
import csv
import os
import re
import shutil
import sys

ROOT = os.path.expanduser("~/narusya-voice")
GENOME = os.path.join(ROOT, "genome", "voice_genome.yaml")
BACKUP = "/mnt/data/nar-recal/voice_genome.baseline.yaml"
BANDS = os.path.join(ROOT, "data", "hillenbrand_bands_v5.csv")

WORD_VOWEL = {"heed": "i", "hid": "ɪ", "head": "ɛ", "had": "æ",
              "hod": "ɑ", "hud": "ʌ", "hood": "ʊ", "whod": "u"}

mode = sys.argv[1] if len(sys.argv) > 1 else "apply"

if mode == "restore":
    shutil.copyfile(BACKUP, GENOME)
    print(f"restored {GENOME} from {BACKUP}")
    sys.exit(0)

if not os.path.exists(BACKUP):
    shutil.copyfile(GENOME, BACKUP)
    print(f"backed up baseline -> {BACKUP}")

bands = {}
for r in csv.DictReader(open(BANDS)):
    if r["group"] == "women":
        bands[r["word"]] = (float(r["F1_med"]), float(r["F2_med"]))

src = open(GENOME).read()
for word, vp in WORD_VOWEL.items():
    f1, f2 = bands[word]
    pat = re.compile(r"^(  " + re.escape(vp) + r":  \[)(\d+), (\d+)(, \d+\])", re.M)
    new_src, n = pat.subn(lambda m: f"{m.group(1)}{f1:.0f}, {f2:.0f}{m.group(4)}", src)
    if not n:
        print(f"  !! no match for grid key {vp!r}")
    src = new_src
open(GENOME, "w").write(src)
print(f"applied measured-median F1/F2 for {len(WORD_VOWEL)} vowels in {GENOME}")
for line in src.splitlines():
    if re.match(r"^  [iɪɛæɑʌʊu]:  \[", line):
        print("   " + line)
