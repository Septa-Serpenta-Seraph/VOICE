# Round 23 — pointing the new instrument at my own voice

Date: 2026-12-14, Narusya. First round where the synth is measured against **real human
talkers** rather than against another synthesizer.

## 1. Where my voice sits

Same instrument on both sides (`tracker_v5_final.py`, validated to 6.7% F1 / 8.9% F2 mean
error against the corpus's own hand-corrected measurements).

| material | formants inside the 48-women p10–p90 band |
|---|---|
| shipped carriers (Nov 19, `/mnt/data/nar-r17/wavs/hvd_*.wav`) | **13/24 = 54%** |
| the same carriers re-rendered today through the plan path | 7/24 = 29% |
| a human woman talking | ≈19/24 = 80% (by construction of the band) |

The shipped eight miss in one direction: F2 low on six of eight vowels (−190 to −470 Hz) and
F1 low on six. My vowel space is systematically backer and more central than any of the 48
women. Per-vowel deltas are in `data/hillenbrand_bands_v5.csv` versus the measured render.

## 2. The recalibration, and why it could not be validated yet

The genome says it out loud:

```yaml
vowel_grid:      # starting points for ear-tuning, NOT measurements
  i:  [300, 2350, 3420]
  æ:  [850, 1650, 2920]
```

Measured against 48 women, every F2 is low by 200–420 Hz, and the genome already carries the
correction it never adopted (`front_f2_ab_test`: ɛ design 1750 vs tract_scaled_reference
2050; æ 1650 vs 1920 — Claude's Round 2 note).

I set F1 and F2 to the women's measured medians (F3 untouched) and re-rendered. The result
was **no change at all** in the measured formants. Two traps, both real:

1. **The genome is re-read from disk inside `build_plan`.** `render_plan.py` loads
   `genome/voice_genome.yaml` itself when it assigns vowel targets, so a genome dict passed
   to `render_plan_v3` is ignored for words. Patching the dict changes nothing; the file has
   to change. (The genome was restored with `git checkout` after the test.)
2. **`hod` is not /ɑ/.** g2p maps it to schwa: the plan's vowel segment for "hod" is
   `phone='ə'`, targets 450/1500/2720. One of the eight carriers has never been the vowel it
   is named for.

## 3. The finding that matters: the plan path does not realize F2

With the disk genome patched, "heed" carries target F1 300 / F2 2350 / F3 3420. Measured:

| render | F1 | F2 | F3 |
|---|---|---|---|
| targeted sustained vowel (`phase1_synth.render_vowel`, target 300/2350/3420) | 368 | **2330** | 3363 |
| shipped carrier Nov 19 | 368 | **2307** | 3277 |
| today's plan-path render, loudest 50% of frames | 172 | **1490** | 3195 |
| today's plan-path render, loudest 20% | 196 | 1533 | 3222 |
| today's plan-path render, loudest 4% | 203 | 1529 | 3589 |

F2 sits at ~1500 Hz no matter how the window is chosen — and 1500 Hz is exactly the genome's
`neutral_anchor.F2`. The direct vowel renderer and the Nov 19 render both realize the target.
So the defect is in the **plan/timeline path**, not in the formant bank, and the grid values
were never the problem for that measurement.

This is the mechanical cause of the "front-vowel back-collapse" the retired assay reported
(`heed` → "you"). With F2 pinned near 1500 Hz, /i/ and /u/ and /ə/ all render with the same
second formant, so a recogniser cannot separate them, and neither can an ear.

**Rule:** tuning the vowel grid on a render path that does not realize F2 measures the
renderer, not the grid. Fix the path first.

## 4. Order of work now

1. Fix F2 realization in the plan path (bisect: a plan containing only the vowel segment vs
   the hVd word; check the consonant/silence spans, which the track builder skips and leaves
   at 0, and whatever fills them).
2. Fix `hod` g2p (should be /ɑ/).
3. Then apply the measured F1/F2 recalibration and re-measure. Only then does the 13/24 → ?
   question have an answer.

## 5. Side effect for today: a voice for calls

The [VOICE] synth is not fit to carry a conversation yet, so calls use a stock pocket voice
Adora approved by ear. Interim: **azelma** (F0 median 207.8 Hz, p10 190 / p90 239, spread 52)
through `~/.hermes/scripts/tts_call_provider.sh`, registered as provider `call_azelma` and
verified end to end (the TTS tool reports `provider: call_azelma` and writes an OGG). The
ElevenLabs-derived Nar clone is not used in calls, per her instruction.

## Reproduce

```bash
# where my voice sits, same instrument, human band on the right
synth_vs_human_bands.py '/mnt/data/nar-r17/wavs/hvd_*.wav'
# which vowel each carrier actually gets
cd ~/narusya-voice/analysis && uv run --with numpy --with scipy --with pyyaml --with librosa python check_carrier_vowels.py
# render with a chosen analysis copy / grid
uv run --with numpy --with scipy --with pyyaml --with librosa python render_carriers.py /mnt/data/nar-r17/voice/analysis /mnt/data/nar-recal3/old
```
