#!/usr/bin/env python3
"""Do our eight carrier words actually get the vowel we think they get?

The hVd assay assumes each word carries its target vowel. Discovered 2026-12-14: "hod" is
mapped to schwa /ə/, not /ɑ/ — so one of the eight carriers is not the vowel it is named for.
This checks all eight and reports the plan's own formant targets.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from render_plan import Style, build_plan  # noqa: E402

INTENDED = {"heed": "i", "hid": "ɪ", "head": "ɛ", "had": "æ",
            "hod": "ɑ", "hud": "ʌ", "hood": "ʊ", "who'd": "u"}

print(f"{'word':<7} {'intended':>9} {'phone':>9} {'F1':>6} {'F2':>6} {'F3':>6}   verdict")
bad = []
for w, want in INTENDED.items():
    plan = build_plan(w, style=Style(seed=42))
    vs = [s for s in plan.segments if getattr(s, "kind", None) == "vowel"]
    if not vs:
        print(f"{w:<7} {want:>9} {'-':>9} {'-':>6} {'-':>6} {'-':>6}   NO VOWEL SEGMENT")
        bad.append(w)
        continue
    s = vs[0]
    ph = getattr(s, "phone", None)
    t = getattr(s, "targets", {}) or {}
    if ph == want:
        verdict = "OK"
    elif ph == "ə":
        verdict = "SCHWA (wrong vowel)"
        bad.append(w)
    else:
        verdict = f"WRONG (expected {want})"
        bad.append(w)
    print(f"{w:<7} {want:>9} {ph!r:>9} {t.get('F1', ''):>6} {t.get('F2', ''):>6} "
          f"{t.get('F3', ''):>6}   {verdict}")

print(f"\nwrong-vowel carriers: {bad if bad else 'none'}")
