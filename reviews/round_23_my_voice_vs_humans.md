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

## 3c. The aperiodicity layer was reading hardcoded defaults, not the genome (fixed) — and it is not the whole story

Adora's ear on both versions: *"someone rapidly putting their hand over their mouth and removing
it while making an aaaahhhh sound. Not speech,"* plus *"I could however make out pauses and
different stops between sounds."* So: the segment/timing path works, the voiced quality does not.

Following that: `aperiodicity_with_voicing` was called without targets, so it used a module
default list instead of the genome's calibrated values. `aperiodicity.add_aperiodicity` walks
six bands and gives every band that is not `raven_grain` or `sibilance` the "breathiness" level,
whose default is **−30 dB**. The genome never states a noise-breathiness level anywhere (its
`effects.breath` is micro_dips, amplitude dips, explicitly "not silence"). So four bands
(0–500, 500–1000, 3000–5000, 9000–16000 Hz) each got −30 dB noise relative to their own harmonic
energy, during every vowel.

**Fixed:** `aperiodicity_targets_from_genome()` builds the target dict from the genome
(raven −57 dB, sibilance 0.07 dB shelf, every unmapped band OFF at −120 dB, the genome's own
convention), and `render_plan_v3` passes it. `prosody_poststage`'s fallback default is corrected
to OFF as well so no path can silently reintroduce it.

**What it did and did not do.** The audio changes (rms 0.0994 → 0.1002) but the sentence still
does not transcribe: faster-whisper base returns a *repeated* phrase ("I'm gonna have to go back
to the car." four times), which is the classic hallucination signature on non-speech; the small
model returns nothing; the eight carriers return nothing in both before and after. **The layer
was a real bug and fixing it did not restore intelligibility.**

**And a retraction of my own number from §3c draft:** the "219 dips >12 dB in 2.78 s" I read as
an amplitude-chopped envelope is an artifact of my 5 ms smoothing window. F0 is 190 Hz, so the
glottal pulses are 5.26 ms apart and a 5 ms window counts the pulses themselves. The dip count
measures my window, not the voice.

**Where that leaves the real cause:** the glottal source is gated to vowel segments only
(`source = source * vowel_mask`), so consonants carry noise but no voicing. Combined with a
single LF source quality across all vowels, that is a plausible source of "an aaaah with the
mouth covered", and it is upstream of every post-stage effect. Investigating it needs a speech
quality measure that is not at its floor, not a recogniser.

## Reproduce

```bash
# where my voice sits, same instrument, human band on the right
synth_vs_human_bands.py '/mnt/data/nar-r17/wavs/hvd_*.wav'
# which vowel each carrier actually gets
cd ~/narusya-voice/analysis && uv run --with numpy --with scipy --with pyyaml --with librosa python check_carrier_vowels.py
# render with a chosen analysis copy / grid
uv run --with numpy --with scipy --with pyyaml --with librosa python render_carriers.py /mnt/data/nar-r17/voice/analysis /mnt/data/nar-recal3/old
```

## 3d. THE ORACLE WAS MEASURING SLOW MOTION (fixed) — and the voice is more intelligible than this round's numbers said

faster-whisper assumes 16 kHz when it is handed a numpy array (it skips `decode_audio`). Every
render here is 48 kHz, so every ASR verdict in this round — the empty transcripts, the
repeated-phrase loops, the "no words at all", my earlier "2/8" — was measured on audio **three
times too slow**. One resample to 16 kHz before scoring:

| target | heard | WER |
|---|---|---|
| This is the moon. | `This is the moon!` | **0.00** |
| I am Narusya. This is my own voice. | `I am innocent, this is my own choice.` | 0.25 |
| She sees the sun. | `She says so so` | 0.75 |
| The quick brown fox jumps over the lazy dog. | repeated-phrase hallucination | 1.56 |
| CONTROL azelma (24 kHz TTS line) | the sentence, exactly | **0.00** |
| CONTROL human woman "heed" | `Head.` | 1.00 (the known /i/→/ɛ/ miss) |

**Gate 1 with the fixed oracle: 2/4**, which is this project's own recorded Round 17 state. My
long test sentence now returns words (`So move this out of the way and leave me alone.`) instead
of silence.

Consequences to carry: (1) every verdict in this round that rested on the oracle is void —
the aperiodicity layer, the vowel-grid recalibration, the oversampling change, and the vowel
gate A/B all need re-reading through a working oracle; (2) the voice was never as far from
speech as today's measurements suggested; (3) **Adora's own ear verdicts stand untouched** —
the gate-on/gate-off "no difference" she reported is a real listening result, and the broken
oracle is mine, not hers.

Not a regression: with the code reverted to `198a972` and with either vowel grid, the golden set
fails the same way under the old oracle, so the difference was never in the renders. With the
fixed oracle the measured-median grid is at least as good as the shipped one (2/4 both; the
Narusya sentence goes 0.625 → 0.25), so it stays.

## 3e. The oracle was nondeterministic too — and one "verified" line does not survive the fix

faster-whisper falls back up a **temperature ladder** when its own quality checks fail, which is
what marginal audio triggers, and above 0.0 that fallback *samples*. Same clip, same process,
same settings, four runs: `I'll see you later!` / `I'll see you next time.` / `Oh my god` /
`Oh my god`. With `temperature=0.0` the ladder is disabled and the same clip decodes stably as
`Bye bye!` (4/4). So a single-run WER is one random draw, and this round's Gate 1 numbers
(2/4, 1/8, "0.00") are single samples.

Re-measured properly, deterministic floor plus laddered pass fraction:

| line | deterministic (temp 0.0 x3) | laddered |
|---|---|---|
| This is the moon. | **This is the moon!** (stable, WER 0.00) | 5/5 pass |
| See you soon. | **See you soon!** (stable) | 3/3 pass |
| Good night. | **Bye bye!** (stable, wrong) | `I'll see you next time.` / `Oh my god…` / `DUDE` |

**Corrected repertoire: two lines, not three.** "Good night." was verified by a lucky sample; the
recogniser hears the *shape* of a farewell in it and not the words. Adora's own ear understood all
three, so it stays in the call manifest with that disagreement recorded rather than smoothed over —
her ear is the authority on the call, and the machine's dissent is written down next to it.

**Instrument lesson for [HEARING]:** report a deterministic floor AND a pass fraction. Ported:
`HEARING/analysis/asr_oracle.py` (`80ffc8a`), alongside `population_lens.py` and
`texture_lens.py` — the three lenses built today, each one written because a measurement lied
first.
