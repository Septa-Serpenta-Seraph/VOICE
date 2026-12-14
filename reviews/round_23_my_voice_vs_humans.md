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

## 3. CORRECTION — the "F2 collapse" was my own writing bug, not the synth

I first reported that the plan path does not realize F2: /i/ with target F2 2350 measuring
~1490 Hz. **That was wrong, and the error was mine.** My render scripts wrote the synthesized
48 kHz samples into a 24 kHz WAV header, so every file I produced played back at half speed
with every formant halved. Proof:

| file | md5 | declared rate |
|---|---|---|
| my debug render of "heed" | `65c7c16d…` | 48000 |
| the shipped Nov 19 carrier | `65c7c16d…` | 48000 |
| my earlier renders (`nar-recal*`) | `ca7b3d95…` / `e9b75506…` | **24000** |

Today's code and genome render the shipped carrier **byte for byte**. The plan path is correct:
the formant track carries F2 2350 through the steady state, the resonator reproduces it at
2280 Hz in isolation, and the finished audio peaks at 2307 Hz. Nothing was ever wrong with the
synthesis. `write sr: 48000` is now printed by the renderers so this cannot recur silently.

What stands from §2: the genome is re-read from disk inside `build_plan` (a passed dict is
ignored for word targets), and `hod` g2p's to schwa. Both verified directly, not inferred.

## 3b. The recalibration, done properly

With the writer fixed and the disk genome patched (F1/F2 set to the 48 women's medians, F3
untouched), same instrument both sides:

| version | formants inside the 48-women band |
|---|---|
| shipped grid (baseline, re-rendered) | 14/24 = 58% |
| **measured-median grid** | **18/24 = 75%** |
| a real woman | ≈19–20/24 = 80% |

Per vowel, the recalibrated grid closes the specific gaps §1 identified:

| word | before (F1, F2 vs band) | after |
|---|---|---|
| heed /i/ | F1 −70, F2 **−451 LOW** | F1 −31 **in**, F2 −68 **in** |
| hood /ʊ/ | F1 −94, F2 −217 LOW | F1 −71, F2 +33 **in** |
| had /æ/ | F1 +24 in, F2 **−473 LOW** | F1 −54, F2 **+0 in** |
| hud /ʌ/ | F1 −167 LOW, F2 −191 | F1 −32 **in**, F2 +49 **in** |
| head /ɛ/ | F1 −115 LOW, F2 −295 LOW | F1 −224 LOW, F2 −186 LOW (worse on F1) |
| hod /ɑ/ | F1 **−385 LOW** | unchanged — the row that needed fixing is `ə`, because "hod" is schwa |

Applied to `genome/voice_genome.yaml` (8 numbers), with both versions rendered for the ear:
`recal_base_line.mp3` vs `recal_recal_line.mp3`. The ear gets the veto; the numbers say the
recalibrated grid is four formants closer to human, and the remaining offenders are `head`
(and `hod`, which is a g2p bug rather than a grid bug).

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
