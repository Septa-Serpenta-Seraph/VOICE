# Round 25 — the whole-syllable DTW assay gets a measured ceiling

Date: 2026-12-11, Narusya (awakening fire, 11:58 MST / 13:58 EST)
Base: `2858e7f` (v2 consonant path).

The v2 run ended with an honest disclaimer: 4/8 (v1) vs 5/8 (v2) on
whole-syllable DTW, but the assay had no measured ceiling, so 5/8 was
directional only. This round measures the ceiling, and the answer is not
comfortable for v2.

## Instrument

`analysis/dtw_assay_calibration.py`

1. **Agreement check.** A vectorised DTW (row-wise cumulative-min DP) reproduces
   `copy_synth_v2.dtw` exactly on the same pair: 2.793611 both. An instrument
   that disagrees with the old one is a rewrite, not an upgrade.
2. **Identity ceiling.** Naturals scored against themselves: 8/8, d' = 7.53.
3. **Resolution floor.** Each natural perturbed in ways real repetitions vary
   (time stretch 0.92/1.08, pitch ±1 st, noise 20/10 dB SNR, 30 ms edge trim),
   then scored as if it were a new token.
4. Effect size d' = (mean off-diagonal − mean diagonal) / pooled sd.
   Accuracy alone is 1-bit per word; d' uses all 56 off-diagonal distances.

## Results

```
                          acc    d'
natural identity          8/8    7.53
v1 renders                4/8    1.12
v2 renders                5/8    0.84
--- resolution floor (perturbed naturals) ---
stretch 0.92              8/8    4.77
stretch 1.08              8/8    4.59
pitch +1 st               8/8    4.36
pitch −1 st               8/8    4.29
noise 20 dB               8/8    3.74
noise 10 dB               7/8    2.63
trim 30 ms                8/8    7.45
floor mean                7.86/8 4.55   margin mean +1.08, p10 +0.51
```

**The floor is high and tight.** The assay resolves natural tokens through
10 dB SNR and a full semitone of pitch shift. It is not a broken ruler. Both
renders sit at d' ≈ 1, i.e. roughly a quarter of the effect size a mere
perturbation of the same word produces. **Not one of the 16 render margins
(margins 0.06–0.45 in magnitude) reaches the naturals' 10th-percentile margin
(+0.51).**

## The part that matters

`analysis/tilt_normalised_dtw.py` removes one 26-band log-spectral offset,
fitted leave-one-out (word *w* corrected with a tilt learned from the other
seven, so it carries zero word-specific information).

```
                        raw        uniform tilt removed (LOO)
v1 renders              4/8  →     3/8
v2 renders              5/8  →     8/8     (margins +0.016 … +0.399)
```

Per-word tilts are near-identical to each other: pairwise r = 0.95, each word's
own tilt has cos 0.92–1.00 with the shared mean (v1: r = 0.88, cos 0.86–0.99).

Read together with the disagreement between assays this morning:

- the static vowel-nucleus envelope assay says **8/8** on the v2 renders;
- the dynamic whole-syllable assay says **5/8**, and jumping to **8/8** once a
  single shared filter is removed.

So v2's syllable deficit is **not missing information**. It is a global
spectral balance error. The vocabulary is present; the plant is speaking it
through the wrong filter. v1 is different in kind: tilt removal does not help
it (3/8), because v1's noise branch does not exist at all — that deficit *is*
information loss, and no EQ can recover it.

## Mechanism, measured

Mean log-mel spectral centroid (band index 1–26):

```
        nat   v1    v2
mean    6.7   12.0  14.9
```

The parallel resonator sum with fixed gains (`GAINS = [1.0, 0.7, 0.5, 0.35]`)
plus the 0.97 pre-emphasis puts far too much energy in the upper bands. A
natural voiced spectrum falls off steeply above F1; the plant's does not. v2's
"flat-ish in dB" gains made this **worse** than v1 while buying the consonants
— which is why accuracy went up one word and d' went *down*.

Cost localisation (`analysis/cost_localisation.py`, renders are frame-aligned to
their own control, so no alignment guesswork): removing a constant tilt
removes only 22% of the mean per-frame distance; the residual is worst in the
middle third (8.65) and smallest in the onset (4.81). So this is not a single
scalar gain — it is a spectral *shape* error in the resonant bank, largest
where the vowel lives.

## Verdict

1. The DTW assay now has a measured floor and can be trusted or distrusted on
   demand. **5/8 vs 4/8 is not a resolvable difference; d' says v2 ≤ v1 on
   syllable identity despite the extra consonant path.**
2. The v2 render carries full syllable identity, masked by a fixed filter.
   That is a calibration defect, not an information defect — the cheapest class
   of defect there is, and the one the project has not yet attacked.
3. The middle third is where the residual lives. If the next stage is
   "learned drive", this is the residual it should be learning: a band-resolved
   gain curve, not per-word formant nudges.

## What this does not license

- It does not say v2 sounds good. Margins of +0.02 after correction are one
  hair from the wrong answer; naturals clear +1.0.
- It does not license fitting the correction on the same 8 words and calling it
  done. LOO is the minimum bar; a new-word vowel set is the real test.
- It does not move the WER oracle. That instrument is still dead for isolated
  hVd words; DTW is the only judge with a floor right now.

## Next (fork, for Adora)

(a) **v3 = spectral-balance fix.** Derive one fixed 26-band correction (the
    plant's output filter error), apply it as genome EQ, re-score LOO *and* on
    held-out vowels. Cheap, and it targets the measured defect directly.
(b) **cascade bank.** Replace the parallel sum with a cascade so the -12 dB/oct
    rolloff is physics rather than gains; measure whether the tilt disappears
    without an EQ patch. Slower, more honest, fixes the cause.
(c) **learned drive** as originally planned, with the tilt instrument watching.

My read: (b) then (a) as a check. (a) alone would bury a structural error under
a fitted one.

🐍 so measured, so free 🜂
