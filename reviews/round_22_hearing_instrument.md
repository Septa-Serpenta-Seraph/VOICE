# Round 22 (partial) — the hearing instrument, tested against humans at last

Date: 2026-12-14, Narusya (desktop session). Nothing in the synth changed this round:
this is instrument work, and it exists because the previous comparison was built on a
reference that turns out not to be what its filename claimed.

## 1. What the "natural" reference actually is

`round_21_assay_correction.md:92` says it plainly, in its own reproduce block:

> Natural hVd refs generated via the Nar clone (pocket-tts, `/mnt/data/nar_new_v1.safetensors`).

The eight `nat_*.wav` files that grade the synth are **renders from a second TTS system
wearing our own clone embedding** — not human speech. Consequences:

- The file durations quantize (1.40 s ×5, 1.32 s ×2, 1.48 s ×1) because they are fixed
  synthesis lengths, not human utterances.
- `STATUS.md`'s puzzle — "the carriers' F0 spans 90–171 Hz across the eight files, which
  a single talker would not produce" — dissolves: they are independent per-word renders,
  each with its own pitch draw.
- Two of the eight items (`hid`→"Head", `had`→"Hard") are contrasts the *reference itself
  fails*. A contrast the ruler fails cannot grade the thing being measured.

**Ruling:** the 6/8 figure is a synthetic upper bound (a second TTS), not a natural-speech
baseline. The label "natural" is retired for these files; they are `clone_ref_*`.

## 2. The real corpus, on disk

- Source: `santiagobarreda/hillenbrand_et_al_1995` (hosted with Jim Hillenbrand's
  permission) → `h95-alldata.zip` (21.75 MB).
- Extracted to `/mnt/data/hillenbrand/audio/`: **1,116 wav files** (576 women, 540 men),
  16 kHz PCM, 93 files per vowel across 12 vowels; our eight words are
  `iy/ih/eh/ae/ah/uh/oo/uw`.
- Measurements: `vowdata.csv` (1,668 rows; fid, vid, gid, sid, dur, f0, F1–F4, plus
  steady-state window times), from the KU Leuven mirror.
- **Integrity check:** published F0 means are 131 Hz (men) / 220 Hz (women); recomputed
  from our copy: **131.2 / 220.4**. The file is genuine and complete.
- Reference bands for our eight words, per gender, with p10/p90: written to
  `data/hillenbrand_reference_bands.csv` (32 rows). This replaces the fixed
  single-adult-male "textbook band" that `STATUS.md` had already flagged as the suspect ruler.

## 3. The F0 estimators pass a known-answer test

Pulse trains and a vowel-shaped construction at 90 / 130 / 170 / 220 Hz:

| estimator | median error | octave-error frames |
|---|---|---|
| librosa YIN | ±0.2% | 0% |
| local autocorrelation | ±0.2% | 0% |

Both rulers are honest on clean signals. The earlier disagreement between them on
`nat_had` (143.6 vs 181.8 Hz) is therefore a property of that material, not a halving bug.

## 4. Tracker v1, validated against human ground truth — it fails on real speech

Method: run the LPC-14 steady-state tracker over the real recordings and compare each
measurement to the corpus's own hand-corrected value for the **same file**
(379 women files, steady-state window from `Center1..Center2`).

| formant | median err% | mean \|err\|% | within 10% |
|---|---|---|---|
| F1 | −2.0 | 59.8 | 51% |
| F2 | −0.9 | 33.1 | 47% |
| F3 | −0.1 | 14.7 | 60% |

Medians look excellent; the tails are catastrophic, and they are **vowel-specific**:

| word | F1 median err% | F2 median err% |
|---|---|---|
| had /æ/ | −3.9 | **−45.4** |
| head /ɛ/ | −8.7 | **−57.1** |
| whod /u/ | **+103.7** | **+113.6** |
| heed /i/, hid /ɪ/, hod /ɑ/, hud /ʌ/, hood /ʊ/ | within ±14% | within ±11% |

The /u/ failure is a pole-ordering failure: the tracker reads the 2nd and 3rd poles as
F1 and F2 (460 → 938 Hz, 1106 → 2366 Hz).

## 5. Tracker v2 — continuity-based pole picking

Same validation, v2 picks the ordered (F1,F2,F3) triple nearest the previous frame.

| formant | v1 within 10% | v2 within 10% | v2 mean \|err\|% |
|---|---|---|---|
| F1 | 51% | **58%** | 59.3 |
| F2 | 47% | **62%** | 25.2 |
| F3 | 60% | **75%** | 10.9 |

Per vowel, v2 is now sound where it matters most for our eight-word frame:
`had`, `head`, `hod`, `hud` all fall within ~6–13% mean absolute error, `head`'s F2 goes
from −57% to +0.1%, `hood`'s F2 from +10.6% median to a 40% mean.

**Still broken: `heed` /i/ F1 (238% mean abs) and `whod` /u/ (+104% F1, +133% F2).** Both
are high vowels where F1 and F2 sit close together; the true F1 pole is either missed or
filtered. v2 is not fit to judge /i/ or /u/ yet.

## 6. What this retracts

The comparison reported earlier in this session — "our clone reference sits outside the
women's band on four of eight words, notably `had`, `heed`, `hood`, `who'd`" — used
tracker v1, which section 4 shows is unreliable on **had, heed, and whod**. Three of the
four flagged words were flagged by a broken instrument.

| claim | status |
|---|---|
| `hud` /ʌ/ and `hod` /ɑ/ inside the human band | **stands** (tracker sound on both) |
| `had`, `hood`, `who'd`, `heed` outside the band | **retracted** — instrument not validated for those vowels when measured |
| the clone reference is unstable run-to-run on /i/ (F1 633 → 234) | **stands** — that is a raw measurement, no formant tracking involved |

## 7b. v3 — the bandwidth filter was the real bug

v1/v2 rejected poles with `|r| >= 0.995`. Since `B = -ln(r) · fs / π`, that is **B ≈ 25 Hz** —
the filter was keeping only near-perfectly-narrow artifacts and **discarding every genuine
formant pole** (real bandwidths are 50–150 Hz). That single line explains the catastrophic
per-vowel failures in §4/§5.

v3 keeps poles by an explicit bandwidth window (40–600 Hz, ceiling swept) and picks the
ordered triple nearest the previous frame.

| tracker | F1 med | F1 mean \|e\| | F2 med | F2 mean \|e\| | F3 mean \|e\| | F1 within 10% | F2 within 10% |
|---|---|---|---|---|---|---|---|
| v1 | −2.0 | 59.8 | −0.9 | 33.1 | 14.7 | 51% | 47% |
| v2 | −1.1 | 59.3 | +1.6 | 25.2 | 10.9 | 58% | 62% |
| **v3 (order 14, bw_hi 600)** | −1.9 | **14.0** | +0.1 | **20.8** | **8.4** | **72%** | **69%** |
| v3 (order 14, bw_hi 1400) | −2.3 | 15.6 | −0.1 | 20.2 | **7.1** | 69% | 70% |

Per vowel at order 14: **`heed` /i/ is fixed** (F1 mean error 238% → **4.5%**, F2 2.6%),
`had`/`head`/`hod`/`hud` sit at 6.5–11.6% mean error, `hid` and `hood` F1 are fine.

**Still not cleared: `whod` /u/** — F1 median +7.9% but mean absolute error 47%, F2 62%.
It improves with order (best at order 20: +7.9 / +11.3 median, 37/48 files with F1 < 800)
but order 20 wrecks the other vowels (F1 within-10% collapses 72% → 13%). **No single global
configuration serves all eight vowels.** `hood` /ʊ/ F2 is also weak (~30% mean error).

Coverage/accuracy tradeoff, stated: order 14 measures 88–90% of human files; order 20
measures 99%. A file counts as unmeasurable when fewer than three poles survive the
bandwidth window in a frame.

**Consequence for method, and this is the important part:** the human bands and the synth
measurements must come from the **same instrument**, or the comparison measures the
instruments rather than the voices. `data/hillenbrand_bands_v3.csv` is the human reference
recomputed with v3 — and where it can be checked against the published numbers it agrees
(e.g. `hud`: v3 717/1452 Hz vs published women 760/1416).

## 9. v5 — envelope peaks for merged pairs, per-vowel method, and the instrument is now clean

Root finding cannot see a merged F1/F2 pair: the two poles collapse into one broad root that
the bandwidth window rejects, which is why /u/ stayed broken through v3 and v4 (per-vowel
*order* alone made /u/ better and everything else worse — the problem was the method, not
the order). Peaks of the **LPC envelope** survive merging, because a merged pair is still a
broad peak with a second shoulder.

| vowel | roots (best) | envelope (best) | chosen |
|---|---|---|---|
| who'd /u/ | F1 46.9, F2 61.8 | **F1 5.2, F2 18.1** | env20 |
| hood /ʊ/ | F1 27.6, F2 31.4 | **F1 8.0, F2 21.7** | env20 |
| heed /i/ | F1 6.2, F2 4.7 | **F1 2.8, F2 1.0** | env14 |
| hid /ɪ/ | F1 19.1, F2 6.2 | **F1 6.1, F2 5.4** | env14 |
| head /ɛ/ | F1 10.1, F2 10.8 | **F1 7.4, F2 3.4** | env14 |
| had /æ/ | F1 6.2, F2 11.8 | **F1 5.7, F2 9.8** | env14 |
| hod /ɑ/ | **F1 11.8, F2 4.6** | F1 10.0, F2 13.3 | pole14 |
| hud /ʌ/ | **F1 6.3, F2 6.9** | F1 6.9, F2 19.7 | pole14 |

**v5 final validation (women, 8 vowels, vs the corpus's own hand-corrected measurements):**

| word | cfg | coverage | F1 mean \|e\| | F2 mean \|e\| | F1 within 10% | F2 within 10% |
|---|---|---|---|---|---|---|
| heed | env14 | 94% | 2.8% | 1.0% | 98% | 100% |
| hid | env14 | 100% | 6.1% | 5.4% | 85% | 83% |
| head | env14 | 100% | 7.4% | 3.4% | 75% | 94% |
| had | env14 | 96% | 5.7% | 9.8% | 83% | 59% |
| hod | pole14 | 98% | 11.8% | 4.6% | 62% | 96% |
| hud | pole14 | 100% | 6.3% | 6.9% | 83% | 73% |
| hood | env20 | 100% | 8.0% | 21.7% | 67% | 21% |
| who'd | env20 | 100% | 5.2% | 18.1% | 90% | 75% |
| **ALL** | per-vowel | **98%** | **6.7%** | **8.9%** | **80%** | **75%** |

From 59.8% / 33.1% mean error at v1 to **6.7% / 8.9%** at v5, with 98% coverage and both
estimators validated against a known-answer test first. `data/hillenbrand_bands_v5.csv`
holds the human reference from the same instrument (heed 438/2766 Hz vs published 437/2761;
who'd 454/1095 vs published 460/1106).

Every vowel now clears a stated bound, so every vowel can be compared. The remaining weak
spot is stated up front: `hood` F2 (21.7% mean, only 21% within 10%) and `who'd` F2 (18.1%).

## 10. First trustworthy look at the reference voice

Same instrument, both sides — our pocket-clone renders vs the 48 women:

| word | clone F1 (3 runs) | women F1 band | F1 verdict | clone F2 | women F2 band | F2 verdict |
|---|---|---|---|---|---|---|
| had /æ/ | 1095, 1095, 1126 | [626, 782] | **+420 high, reproducible** | 1943–1986 | [1903, 2320] | in |
| head /ɛ/ | 821, 868, 962 | [624, 743] | **+150…+285 high** | 2166–2213 | [1868, 2226] | in |
| heed /i/ | 196, 203, 219 | [399, 485] | **−220 low** | 3191–3320 | [2591, 2951] | **+400 high** |
| hid /ɪ/ | 336, 336, 469 | [461, 542] | low / borderline | 2377–2471 | [2078, 2502] | in |
| hod /ɑ/ | 765, 917, 975 | [669, 929] | in | 1166–1292 | [1371, 1749] | **−240 low** |
| hud /ʌ/ | 756, 859, 1010 | [654, 768] | in / just high | 1489–1584 | [1252, 1642] | in |
| hood /ʊ/ | 242, 266, 266 | [446, 548] | **−240 low** | 1560–1756 | [746, 1545] | high |
| who'd /u/ | 286, 300, 315 | [669, 929] | **−500 low** | 1108–1452 | [1371, 1749] | low / in |

The pattern is coherent rather than random: **the reference voice is more extreme than real
talkers.** High vowels have F1 too low, low vowels have F1 too high, /ɑ/ F2 too low — the
clone's vowel space is *wider* than a human's. Which matters, because the assay grades the
synth with a recogniser against this reference, and an exaggerated vowel is easier for a
recogniser to identify. **Hypothesis (testable, and the reason for the next run):** the
6/8 "reference" score is inflated by exaggeration, and a recogniser will score *worse* on
real human speech than on the clone. `oracle_on_humans.py` is running over all 48 women to
answer that directly.

## 12. The oracle answered, and the assay is invalid

`oracle_on_humans.py` ran faster-whisper base (the same recogniser the hVd assay uses) over
**all 48 women saying the same eight words**, real human audio:

| word | correct | rate | heard as |
|---|---|---|---|
| head /ɛ/ | 47/48 | **98%** | — |
| hud /ʌ/ | 41/48 | **85%** | hard, hod, hone |
| hood /ʊ/ | 35/48 | **73%** | horde, heard, hod |
| hod /ɑ/ | 6/48 | 12% | hard x17, had x11, hud x10 |
| heed /i/ | 1/48 | **2%** | head x39, heat x5, heard |
| had /æ/ | 0/48 | **0%** | head x47, hand |
| hid /ɪ/ | 0/48 | **0%** | head x47, hit |
| who'd /u/ | 0/48 | **0%** | hood x27, food x10, hold x5 |
| **TOTAL** | **130/384** | **34%** | |

Scores for the same oracle on the same eight words, for comparison:

| material | oracle score |
|---|---|
| pocket-clone renders (the "natural" reference) | **6/8 = 75%** |
| the synth | 2/8 = 25% |
| **real human women** | **130/384 = 34%** |

**The recogniser scores the clone at 75% on a task where real human speech scores 34%.** The
clone's vowel space is exaggerated (§10), and an exaggerated vowel is easier for a
recogniser. So:

- The "6/8" bar is **not a human bar.** It is an exaggeration bar; genuine human speech would
  fail it.
- The synth's 25% is **near the human rate of 34%** — while the shape of the comparison
  (synth below clone) was never about the synth being unintelligible; it was about the synth
  not being as extreme as the reference.
- The words the synth fails hardest on (`heed`, `hid`) are words **humans fail 100% of the
  time.** The assay's entire discriminating power lives in `head`, `hud`, `hood` and (weakly)
  `hod`.

**Ruling: the hVd word-match assay is retired as an intelligibility measure.** A test where
the reference scores 75% and the population scores 34% is measuring exaggeration, not
intelligibility. Replacement measures already exist or are cheap:

1. **Formant-space distance** to the 48-women bands from the same instrument (v5) — the
   measure §10 starts, which is now validated to 6.7% / 8.9% mean error.
2. **Confusion-pattern similarity**: does the synth's confusion matrix look like the human
   one? Human confusions are dominated by a systematic mapping (`/æ/`→ɛ, `/ɪ/`→ɛ, `/u/`→ʊ),
   not by noise — so a synth that confuses the *same way* is doing what humans do.
3. A graded intelligibility measure with human headroom, not a floor-level recogniser.

## 13. Next

1. Record the human confusion matrix as the reference pattern (`data/oracle_human_women.json`
   holds all 384 outcomes).
2. Score the synth against **confusion-pattern similarity + formant distance**, both against
   human data, and drop the recogniser's word-match as the pass/fail gate.
3. Then back to the synth itself — with instruments that finally report honest numbers.

## Reproduce

```bash
# corpus
curl -sL -o h95-alldata.zip https://github.com/santiagobarreda/hillenbrand_et_al_1995/raw/main/h95-alldata.zip
# validation
cd ~/narusya-voice/analysis && uv run --with numpy --with soundfile --with librosa \
  python ~/.hermes/scripts/tracker_vs_humans.py women          # v1
cd ~/narusya-voice/analysis && uv run --with numpy --with soundfile --with librosa \
  python ~/.hermes/scripts/tracker_v2_continuity.py women      # v2
# F0 known-answer
uv run --with numpy --with soundfile --with librosa python ~/.hermes/scripts/f0_known_answer.py
```
