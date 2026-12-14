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

## 8. Next

1. `/u/` needs either a per-vowel configuration (the reference bands are per-vowel already)
   or a different estimator (cepstral / Praeger-style Burg with adaptive order). Until then
   **no claim about /u/ formants is reported.**
2. Re-do the eight-word comparison against all 48 women with v3, same instrument both sides.
3. Only then re-run the hVd intelligibility assay with human audio replacing `clone_ref_*`.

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
