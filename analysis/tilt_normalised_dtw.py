#!/usr/bin/env python3
"""Is the copy-synth syllable deficit a global spectral tilt?

The calibrated DTW assay says both renders sit near chance (v1 d'=1.12, v2
d'=0.84) while perturbed naturals score d'~4.5 and 7.9/8. The cost
localisation says the per-frame distance is large in every third and only 22%
of it is removed by subtracting a constant tilt.

This asks the sharper question. Fit ONE 26-number tilt vector on the renders
and remove it, then re-score. The correction is fitted leave-one-out (word w is
corrected with a tilt learned from the other seven), so it carries no
word-specific information at all — if accuracy jumps, the missing information
is a global filter gain, not a vowel distinction. If it does not jump, the
plant is losing something that varies within the syllable, and no amount of
tilt correction will find it.

Usage: python3 tilt_normalised_dtw.py
"""
import os, sys
import numpy as np
import soundfile as sf
import librosa

sys.path.insert(0, '/home/adora/narusya-voice/analysis')
import copy_synth_v2 as cs
from dtw_assay_calibration import dtw_fast, logmel_path

WORDS = cs.WORDS


def score(q, ref, label):
    ok = 0
    margins = []
    for i, w in enumerate(WORDS):
        d = {k: dtw_fast(q[w], ref[k]) for k in WORDS}
        own = d[w]
        best_other = min(v for k, v in d.items() if k != w)
        margins.append(best_other - own)
        ok += int(best_other > own)
    print(f"  {label:34s} {ok}/{len(WORDS)}   margin mean {np.mean(margins):+.3f} "
          f"min {np.min(margins):+.3f} max {np.max(margins):+.3f}")
    return ok, np.array(margins)


def main():
    nat = {w: logmel_path(os.path.join(cs.NAT_DIR, f'nat_{w}.wav')) for w in WORDS}

    for prefix in ('v1', 'v2'):
        gen = {}
        for w in WORDS:
            p = os.path.join(cs.OUT, f'{prefix}_{w}.wav')
            if os.path.exists(p):
                gen[w] = logmel_path(p)
        if len(gen) != len(WORDS):
            print(f'[{prefix}] renders missing, skipped')
            continue

        print(f'\n[{prefix}]')
        score(gen, nat, 'raw renders')

        # leave-one-out global tilt: the 26-vector is learned from the other 7
        corrected = {}
        for w in WORDS:
            deltas = []
            for k in WORDS:
                if k == w:
                    continue
                n = min(len(gen[k]), len(nat[k]))
                deltas.append(gen[k][:n] - nat[k][:n])
            delta = np.concatenate(deltas).mean(axis=0)
            corrected[w] = gen[w] - delta
        score(corrected, nat, 'uniform tilt removed (LOO)')

        # and the same with a per-word tilt: the ceiling this correction can reach
        selfcorr = {}
        for w in WORDS:
            n = min(len(gen[w]), len(nat[w]))
            delta = (gen[w][:n] - nat[w][:n]).mean(axis=0)
            selfcorr[w] = gen[w] - delta
        score(selfcorr, nat, 'per-word tilt removed (cheating)')

        # diagnostic: how consistent are the per-word tilts with each other?
        D = []
        for w in WORDS:
            n = min(len(gen[w]), len(nat[w]))
            D.append((gen[w][:n] - nat[w][:n]).mean(axis=0))
        D = np.array(D)
        C = np.corrcoef(D)
        off = C[~np.eye(len(WORDS), dtype=bool)]
        print(f"  per-word tilt consistency: pairwise r = {C.mean() if False else C[np.triu_indices(8,1)].mean():.3f} "
              f"(min {off.min():.3f}, max {off.max():.3f})")
        # cosine of each tilt to the shared mean tilt
        mu = D.mean(axis=0)
        cos = [float(np.dot(d, mu) / (np.linalg.norm(d) * np.linalg.norm(mu) + 1e-12)) for d in D]
        print(f"  each word's tilt vs the shared mean tilt: cos = "
              f"{[round(c, 2) for c in cos]}")


if __name__ == '__main__':
    main()
