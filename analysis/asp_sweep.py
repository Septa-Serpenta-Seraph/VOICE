#!/usr/bin/env python3
"""Aspiration sweep with the working oracle. The log says the Round 15 rejection of aspiration
was metric-driven (band-energy fraction), and that it should be re-judged on WER + peak
prominence. Mechanism worth testing: noise between harmonics excites formants that sit between
harmonics, which is the documented /i/ F1 starvation."""
from lever_grid import run

print("=== aspiration sweep, fixed oracle, 8 sentences ===")
for db in (-30.0, -35.0, -40.0, -45.0, -50.0, -60.0):
    run(f"asp_{int(db)}dB", aspiration_db=db)
print("\nsee /mnt/data/lever_grid.jsonl")
