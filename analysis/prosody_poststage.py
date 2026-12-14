#!/usr/bin/env python3
"""
VOICE — Phase 4 Step 3+4: Prosody and Post-Stage Rewire

Integrates prosody properly into the frame renderer:
  - Accent placement (content words, nuclear accent largest)
  - Question rise anchored to final accented syllable
  - Pause insertion at phrase boundaries (from tiers)
  - Micro-dips at boundaries (15%, 5-15ms)
  - Phrase-final lengthening (1.3-1.6x)

Post-stage rewire (Claude's risk #5, #8):
  - Fixed tilt curve (not re-fitted per signal)
  - sub_bass_purr pitch-locked to F0 track (not fixed sine)
  - aperiodicity gated on voiced segments (voicing mask)
  - Effects applied as tracks, not post-processing

Usage:
    python prosody_poststage.py --demo     # render with full prosody + effects
    python prosody_poststage.py --verify   # compare to Step 2
"""

import argparse
import os
import sys

import numpy as np
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from render_plan import (RenderPlan, Style, Segment, build_plan, SR, FRAME_MS,
                        PHONE_TABLE, FUNCTION_WORDS, _is_vowel)
from time_varying import (build_f0_track, apply_transitions, render_plan_v2,
                          _lf_source_frame, _resonator_coeffs, _lfilter_safe,
                          effort_to_rd, effort_to_f0_shift)
from frame_renderer import load_genome

SR = 48000
FRAME_SAMPLES = int(5.0 * SR / 1000)


# ── Prosody planner (improved) ───────────────────────────────────────────

def plan_prosody_v2(plan: RenderPlan) -> RenderPlan:
    """Improved prosody planner with proper accent placement and boundaries."""
    from render_plan import PHONE_DURATIONS_MS

    # Idempotence guard: build_plan already ran plan_prosody. Re-running the
    # planner here appended anchors/events and rescaled durations on every
    # render, so the same plan rendered differently each time. A plan that is
    # already marked planned is rendered as-is.
    if plan.provenance.get("prosody_planned"):
        return plan

    rate_scale = 142.5 / plan.style.rate_wpm if plan.style.rate_wpm > 0 else 1.0
    t = 0.0
    for seg in plan.segments:
        if seg.kind == "silence":
            seg.t0 = t
            seg.t1 = t
            continue
        base_ms = PHONE_DURATIONS_MS.get(seg.kind, 70)
        if seg.stress >= 1:
            base_ms *= 1.3
        word = plan.words[seg.word] if seg.word < len(plan.words) else ""
        if word.lower() in FUNCTION_WORDS:
            base_ms *= 0.85
        dur_s = base_ms * rate_scale / 1000.0
        seg.t0 = t
        seg.t1 = t + dur_s
        t = seg.t1

    # Phrase-final lengthening on last syllable of utterance
    if plan.segments:
        last_vowel_idx = None
        for i in range(len(plan.segments) - 1, -1, -1):
            if plan.segments[i].kind in ("vowel", "diphthong"):
                last_vowel_idx = i
                break
        if last_vowel_idx is not None:
            seg = plan.segments[last_vowel_idx]
            dur = seg.t1 - seg.t0
            seg.t1 = seg.t0 + dur * 1.4
            # Shift subsequent segments
            shift = seg.t1 - (seg.t0 + dur)
            for j in range(last_vowel_idx + 1, len(plan.segments)):
                plan.segments[j].t0 += shift
                plan.segments[j].t1 += shift

    # F0 anchors: accents on content words, nuclear accent largest
    anchor_hz = 190.0 * (1.0 + 0.03 * plan.style.effort)
    accents = []
    for seg in plan.segments:
        if seg.voiced and seg.stress >= 1:
            word = plan.words[seg.word] if seg.word < len(plan.words) else ""
            if word.lower() not in FUNCTION_WORDS:
                accents.append((seg, 0.08))  # +8% accent

    # Nuclear accent: last content word's stressed syllable gets larger boost
    if accents:
        last_accent_seg, _ = accents[-1]
        for i, (seg, boost) in enumerate(accents):
            if seg is last_accent_seg:
                accents[i] = (seg, 0.12)  # nuclear: +12%

    for seg, boost in accents:
        plan.f0_anchors.append(__import__("render_plan").Anchor(
            t=(seg.t0 + seg.t1) / 2,
            value=anchor_hz * (1 + boost),
            reason="accent" if boost < 0.12 else "nuclear_accent",
        ))

    # Declination end (max t1: boundary silences may be appended out of order)
    if plan.segments:
        last_t = max(s.t1 for s in plan.segments)
        sentence_type = plan.provenance.get("sentence_type", "statement")
        if sentence_type == "question":
            # Question rise: floor at 25% even with register scaling
            rise = max(0.25, 0.325 * plan.style.register_scale)
            plan.f0_anchors.append(__import__("render_plan").Anchor(
                t=last_t - 0.05,
                value=anchor_hz * (1 + rise),
                reason="question_rise",
            ))
        else:
            declination_end = anchor_hz * (1 - 0.15 * plan.style.register_scale)
            plan.f0_anchors.append(__import__("render_plan").Anchor(
                t=last_t,
                value=declination_end,
                reason="declination_end",
            ))

    # Pauses: insert silence segments at phrase boundaries
    # (simplified: add sentence-tier pause at end)
    sentence_type = plan.provenance.get("sentence_type", "statement")
    if sentence_type in ("statement", "question", "exclamation"):
        pause_dur = 0.4  # sentence tier midpoint
        # Add as event, not segment
        plan.events.append(__import__("render_plan").Event(
            kind="pause",
            t=plan.segments[-1].t1 if plan.segments else 0.0,
            duration_ms=pause_dur * 1000,
            tier="sentence",
        ))

    # Micro-dips at phrase boundaries
    plan.events.append(__import__("render_plan").Event(
        kind="micro_dip",
        t=plan.segments[-1].t1 if plan.segments else 0.0,
        duration_ms=10.0,
        tier="sentence",
    ))

    return plan


# ── Post-stage: fixed tilt, pitch-locked sub-bass, voicing mask ────────

def apply_fixed_tilt(signal, sr=SR):
    """Apply a fixed spectral tilt correction, zero-phase and local.

    The old implementation multiplied the whole-signal FFT by a gain curve,
    which is a circular convolution: it smeared voiced energy into phrase
    pauses and added +12 dB at 24 kHz while cutting below 1 kHz. A first-order
    shelf with a forward-backward pass stays bounded at DC and Nyquist and
    cannot ring across a pause into audibility.

    Honest calibration note: a first-order shelf is *not* a dB/octave tilt.
    Over the 100-4000 Hz measurement band this one moves the PSD slope by
    ~0.9 dB/oct (measured), not the +2.7 dB/oct the retired `fixed_tilt_curve`
    comment implied. It is a fixed curve — the same filter for every signal —
    so effort differences survive, but it does not by itself land speech on
    the genome's -1.30 dB/oct. That gap is measured in gate2_speech.py.
    """
    from scipy.signal import butter, sosfiltfilt
    # shelf: +2.7 dB above ~1 kHz, 0 dB below. First order is gentle and
    # bounded; filtfilt removes phase distortion.
    sos = butter(1, 1000.0, btype="high", fs=sr, output="sos")
    high = sosfiltfilt(sos, signal)
    gain = 10 ** (2.7 / 20.0) - 1.0  # ≈ 0.355 extra above the shelf
    shaped = signal + high * gain
    peak = np.max(np.abs(shaped))
    if peak > 0.95:
        shaped = shaped * (0.95 / peak)
    return shaped


# Genome effects.sub_bass: subharmonic at F0/2, carrier level set by the
# genome's own calibration rule (detection_threshold_then_0.7), LFO 3-5 Hz
# at 0.9% depth, gated to sustained voiced segments. Carrier level and LFO
# depth are separate parameters; multiplying them was the old double-apply.
#
# NARUSYA'S LISTENING RULING (2026-11-18, via HEARING): -18 dB is wrong.
# At -18 dB the subharmonic captures pitch tracking ("This is the moon."
# reads 91.9 Hz against a 182.9 Hz no-sub baseline, an octave down) — the
# genome's naming rule says subliminal or it is too loud. Measured capture
# threshold is about -34 dB; 0.7x amplitude below that is -37 dB, which
# holds all ten golden sentences within 0.2 Hz of baseline. The genome's
# level_db is amended to -37 by changelog entry on this date.
SUB_BASS_LEVEL_DB = -37.0
SUB_BASS_LFO_HZ = 4.0
SUB_BASS_LFO_DEPTH_PCT = 0.9


def pitch_locked_sub_bass(f0_track, sr=SR, level_db=SUB_BASS_LEVEL_DB,
                          lfo_hz=SUB_BASS_LFO_HZ,
                          lfo_depth_pct=SUB_BASS_LFO_DEPTH_PCT,
                          reference_peak=1.0):
    """Generate pitch-locked sub-bass (F0/2) following the F0 track.

    Unlike sub_bass_purr (fixed sine at f0/2), this tracks the integrated F0
    contour. `level_db` is the carrier level relative to the main signal's
    peak; `lfo_depth_pct` is the slow amplitude wander on top of it.
    """
    n = len(f0_track)
    t = np.arange(n) / sr
    # Instantaneous phase for F0/2
    phase = np.zeros(n)
    phase[0] = 0
    for i in range(1, n):
        phase[i] = phase[i-1] + np.pi * f0_track[i-1] / sr  # half frequency
    # LFO for "living" quality
    lfo = 1.0 + (lfo_depth_pct / 100.0) * np.sin(2 * np.pi * lfo_hz * t)
    amp = (10 ** (level_db / 20.0)) * reference_peak
    return amp * np.sin(phase) * lfo


def aperiodicity_targets_from_genome(genome):
    """The genome's calibrated aperiodicity, and nothing else.

    `aperiodicity.add_aperiodicity` walks six bands and gives every band that is not
    raven_grain or sibilance the "breathiness" level. Its module default is -30 dB, which the
    genome never specifies anywhere: the genome's `effects.breath` is micro_dips (5-15 ms
    amplitude dips), not noise. With that default, four bands (0-500, 500-1000, 3000-5000,
    9000-16000 Hz) each received -30 dB noise relative to their own harmonic energy during
    every vowel — a broadband hiss and rumble under the speech, and the reason a sentence that
    Adora described as "someone putting their hand over their mouth while going aaaahhhh"
    produced no words for a recogniser. Unmapped bands are OFF (the genome's own convention,
    used for the aspiration knob: level_db -120 = OFF).
    """
    off = -120.0
    eff = genome.get("effects", {}) if genome else {}
    raven = eff.get("raven_grain", {}) or {}
    sib = eff.get("sibilance", {}) or {}
    shelf = sib.get("shelf_db", 0.07)
    if isinstance(shelf, (list, tuple)):
        shelf = float(np.mean(shelf))
    return {
        "raven_grain": {"band": tuple(raven.get("band_hz", [1000, 3000])),
                        "level_db": float(raven.get("level_db", -57.0))},
        "sibilance": {"band": tuple(sib.get("band_hz", [5000, 9000])),
                      "shelf_db": float(shelf)},
        "breathiness": {"band": (0, 16000), "level_db": off},
    }


def aperiodicity_with_voicing(signal, voicing_mask, sr=SR, targets=None, seed=42):
    """Apply aperiodicity with voicing mask (no noise under pauses/unvoiced)."""
    from aperiodicity import add_aperiodicity

    if targets is None:
        targets = {
            "raven_grain": {"band": (1000, 3000), "level_db": -57.0},
            "sibilance": {"band": (5000, 9000), "shelf_db": 0.07},
            # OFF, not -30: see aperiodicity_targets_from_genome. The genome has no broadband
            # noise-breathiness level, and inventing one buries the speech.
            "breathiness": {"band": (0, 16000), "level_db": -120.0},
        }

    # Apply aperiodicity to full signal
    mixed, noise = add_aperiodicity(signal, sr=sr, targets=targets, seed=seed)

    # Gate noise by voicing mask. Round 13 §2.11: the old code smoothed the
    # mask (5ms) then discarded it with `np.where(mask > 0.5, ...)`, a hard
    # threshold that reintroduced the edge and left the smoothing dead. Use
    # the smoothed mask itself as a crossfade so noise fades in/out over 5ms
    # and cannot click at voicing boundaries.
    if voicing_mask is not None:
        from scipy.ndimage import gaussian_filter1d
        mask = gaussian_filter1d(voicing_mask.astype(float),
                                 sigma=max(1, int(0.005 * sr)))
        mask = np.clip(mask, 0.0, 1.0)[:len(mixed)]
        mixed = signal[:len(mixed)] * (1 - mask) + mixed * mask

    return mixed


# ── Consonant branch ──────────────────────────────────────────────────────
# Consonants are synthesized by their own modules (fricatives.py, nasals.py,
# consonants_v2.py) and mixed into the output. The main resonator path renders
# vowels/diphthongs only — see render_plan_v3.

CONSONANT_KINDS = ("fricative", "nasal", "stop", "affricate", "liquid", "glide")

# Relative level of the consonant branch vs. the (pre-normalization) vowel
# peak. 0.5 ≈ -6 dB. Tuned by measurement — see analysis/consonant_level.py.
CONSONANT_GAIN = 0.5


def synthesize_segment_consonant(seg, sr, seed, next_formants=None):
    """Dispatch one consonant segment to its synthesizer.

    Returns a float array of length int((seg.t1-seg.t0)*sr), or None when the
    phone has no synthesizer (caller skips it silently).

    next_formants: {"F1": hz, "F2": hz, "F3": hz} of the following vowel.
    Used to shape /h/ aspiration — without it /h/ is flat white noise.
    """
    dur = seg.t1 - seg.t0
    if dur <= 0:
        return None

    if seg.kind == "fricative":
        from fricatives import synthesize_fricative, FRICATIVE_SPECS
        key = f"/{seg.phone}/"
        if key not in FRICATIVE_SPECS:
            return None
        return synthesize_fricative(key, duration=dur, sr=sr, seed=seed,
                                    vowel_formants=next_formants)

    if seg.kind == "nasal":
        from nasals import synthesize_nasal, NASAL_TARGETS
        key = f"/{seg.phone}/"
        if key not in NASAL_TARGETS:
            return None
        return synthesize_nasal(key, duration=dur, sr=sr, seed=seed)

    from consonants_v2 import synthesize_consonant
    # Round 23: the stop branch accepted following_vowel_formants and never received it, so
    # burst spectra and the burst->vowel locus ring were absent. Pass what the fricative branch
    # already gets.
    return synthesize_consonant(seg.phone, dur, sr, rng=np.random.default_rng(seed),
                                following_vowel_formants=next_formants)


def render_plan_v3(plan, genome, overrides=None):
    """Render with full prosody + post-stage (tilt, sub-bass, aperiodicity as tracks).

    overrides: optional dict for Gate 3 perturbation — keys may include
    'f0_target' (Hz), 'rd' (LF openness), and 'effect_scale' (dict of effect
    name -> depth multiplier). None (default) leaves the render unchanged.
    """
    import dataclasses
    import frame_renderer as fr
    from time_varying import build_f0_track, apply_transitions, _lf_source_frame

    overrides = overrides or {}

    # Population-lens levers (Gate 3 style, off by default). Measured against the stock pocket
    # voice on 45 aligned words, this voice is +93% in spectral centroid and 5.3 dB/oct flatter
    # in tilt, and carries 2.6 semitones of pitch movement where the accepted voice carries 4.8.
    rs = overrides.get("register_scale")
    if rs is not None:
        plan = dataclasses.replace(
            plan, style=dataclasses.replace(plan.style, register_scale=float(rs)))

    # Prosody FIRST: the planner reassigns segment timings, so the output
    # buffer must be sized from the planned durations, not the pre-plan ones.
    plan = plan_prosody_v2(plan)

    # Segments are NOT guaranteed time-ordered: plan_prosody appends boundary
    # silences at the end of the list. Size from the max end time, or an
    # internal pause becomes segments[-1] and the buffer is cut mid-utterance.
    total_duration = max((s.t1 for s in plan.segments), default=1.0)
    n_total = int(total_duration * SR) + FRAME_SAMPLES

    overrides = overrides or {}
    f0_target = overrides.get("f0_target")

    # Build F0 track
    f0_track = build_f0_track(plan, n_total, f0_target=f0_target)

    # Phase-6 hook: an externally supplied control track replaces the planner's own for that
    # parameter. This is the interface a learned drive would use (predict the control, keep the
    # synth and the genome identity), and it is also how a control trajectory measured from
    # ANOTHER voice can be transplanted to test whether this engine can be intelligible at all
    # when its control is good.
    ext_f0 = overrides.get("f0_track_array")
    if ext_f0 is not None:
        e = np.asarray(ext_f0, dtype=float)[:n_total]
        if len(e) < n_total:
            e = np.concatenate([e, np.full(n_total - len(e), e[-1] if len(e) else 190.0)])
        f0_track = np.clip(e, 75.0, 600.0)

    # Build formant tracks
    anchor = genome["filter"]["neutral_anchor"]
    default_formants = {
        "F1": anchor.get("F1", {}).get("hz", 450) if isinstance(anchor.get("F1"), dict) else anchor.get("F1", 450),
        "F2": anchor.get("F2", {}).get("hz", 1500) if isinstance(anchor.get("F2"), dict) else anchor.get("F2", 1500),
        "F3": anchor.get("F3", {}).get("hz", 2770) if isinstance(anchor.get("F3"), dict) else anchor.get("F3", 2770),
        "F4": anchor.get("F4", {}).get("hz", 3100) if isinstance(anchor.get("F4"), dict) else anchor.get("F4", 3100),
    }
    default_bw = {"F1": 80, "F2": 100, "F3": 120, "F4": 150}

    formant_tracks = {f"F{i}": np.zeros(n_total) for i in range(1, 5)}
    bw_tracks = {f"F{i}": np.zeros(n_total) for i in range(1, 5)}

    for seg in plan.segments:
        if seg.kind == "silence" or seg.kind in CONSONANT_KINDS:
            continue
        t0_s = int(seg.t0 * SR)
        t1_s = min(int(seg.t1 * SR), n_total)
        if t0_s >= t1_s:
            continue
        targets = seg.targets if seg.targets else default_formants
        targets = dict(targets)  # copy; do not mutate the plan
        if "f3_scale" in overrides:
            targets["F3"] = targets.get("F3", default_formants["F3"]) * float(overrides["f3_scale"])
        for f in ["F1", "F2", "F3", "F4"]:
            val = targets.get(f, default_formants[f])
            formant_tracks[f][t0_s:t1_s] = val
            bw_tracks[f][t0_s:t1_s] = default_bw[f]
        if seg.kind == "diphthong" and seg.onset and seg.offset:
            grid = genome["vowel_grid"]
            if seg.onset in grid and seg.offset in grid:
                onset_f = grid[seg.onset]
                offset_f = grid[seg.offset]
                n_seg = t1_s - t0_s
                for fi, fk in enumerate(["F1", "F2", "F3"]):
                    t_norm = np.arange(n_seg) / max(n_seg - 1, 1)
                    t_smooth = 0.5 * (1 - np.cos(np.pi * t_norm))
                    vals = onset_f[fi] + (offset_f[fi] - onset_f[fi]) * seg.reach * t_smooth
                    formant_tracks[fk][t0_s:t1_s] = vals

    for f in ["F1", "F2", "F3", "F4"]:
        last = default_formants[f]
        for i in range(n_total):
            if formant_tracks[f][i] == 0:
                formant_tracks[f][i] = last
            else:
                last = formant_tracks[f][i]

    formant_tracks = apply_transitions(
        plan, genome, formant_tracks,
        f3_scale=overrides.get("f3_scale"))

    # Phase-6 hook (see the f0 override above): externally supplied formant tracks.
    ext_fmt = overrides.get("formant_tracks")
    if ext_fmt:
        for kname, arr in ext_fmt.items():
            if kname not in formant_tracks:
                continue
            a = np.asarray(arr, dtype=float)[:n_total]
            if len(a) < n_total:
                a = np.concatenate([a, np.full(n_total - len(a), a[-1] if len(a) else 500.0)])
            formant_tracks[kname] = a

    # Voicing mask
    voicing_mask = np.zeros(n_total)
    for seg in plan.segments:
        if seg.voiced:
            t0_s = int(seg.t0 * SR)
            t1_s = min(int(seg.t1 * SR), n_total)
            voicing_mask[t0_s:t1_s] = 1.0

    # Rd track (Gate 3: allow explicit override)
    rd_override = overrides.get("rd")
    rd_base = rd_override if rd_override is not None else effort_to_rd(plan.style.effort)
    rd_track = np.full(n_total, rd_base)

    # Generate source
    source = np.zeros(n_total)
    phase_state = {"pos_in_cycle": 0.0}
    rng_src = np.random.default_rng(plan.style.seed)

    for frame_start in range(0, n_total, FRAME_SAMPLES):
        frame_end = min(frame_start + FRAME_SAMPLES, n_total)
        frame_len = frame_end - frame_start
        mid = frame_start + frame_len // 2
        f0_hz = f0_track[mid]
        rd = rd_track[mid]
        f0_hz = max(75.0, min(600.0, f0_hz))
        frame_source, phase_state = _lf_source_frame(
            f0_hz, rd, frame_len, phase_state, SR, 0.7, rng_src
        )
        source[frame_start:frame_end] = frame_source

    # Gate the glottal source to vowel regions. Consonants are rendered by
    # their own branch (below); without this gate the resonator path renders
    # every consonant as a short neutral vowel, which buries the real
    # consonant audio and makes the utterance unintelligible.
    vowel_mask = np.zeros(n_total)
    for seg in plan.segments:
        if seg.kind in ("vowel", "diphthong"):
            t0_s = int(seg.t0 * SR)
            t1_s = min(int(seg.t1 * SR), n_total)
            vowel_mask[t0_s:t1_s] = 1.0
    from scipy.ndimage import gaussian_filter1d
    vowel_mask = gaussian_filter1d(vowel_mask, sigma=max(1, int(0.004 * SR)))
    # Gate 3 diagnostic: vowel_gate=False leaves the glottal source running through consonants,
    # which is what real speech does (voicing continues through voiced consonants, and the
    # formant transitions are what make an utterance intelligible). The hard gate switches the
    # voice off ~10 times in a 2.8 s sentence, which is audible as an amplitude-chopped vowel.
    if overrides.get("vowel_gate", True):
        source = source * vowel_mask

    # Syllable-level amplitude dynamics (Gate 3 lever, off by default): the rendered sentences
    # carry LESS envelope movement than real speech (spread 8.1 dB against a human's 12.1), and
    # an unmodulated wall of sound is a plausible part of "a hand over the mouth" texture. A
    # stress-marked gain of 0.8/1.0/1.25 smoothed over 30 ms is the smallest honest version.
    if overrides.get("stress_amp"):
        amp = np.ones(n_total)
        for seg in plan.segments:
            if seg.voiced:
                amp[int(seg.t0 * SR):min(int(seg.t1 * SR), n_total)] = \
                    {0: 0.8, 1: 1.0, 2: 1.25}.get(int(seg.stress), 1.0)
        amp = gaussian_filter1d(amp, sigma=max(1, int(0.03 * SR)))
        source = source * amp

    # Run resonators
    output = np.zeros(n_total)
    resonator_state = {}
    # Per-formant output gains: genome field if present, overridable per render (Gate 3 lever).
    # The parallel bank sums its four resonators at unity, which is a choice, not a law: real
    # vowels have F1 dominant and higher formants progressively weaker.
    formant_gains = dict((genome.get("filter", {}) or {}).get("formant_gains", {}) or {})
    formant_gains.update(overrides.get("formant_gains", {}) or {})

    for frame_start in range(0, n_total, FRAME_SAMPLES):
        frame_end = min(frame_start + FRAME_SAMPLES, n_total)
        frame_len = frame_end - frame_start
        if frame_len == 0:
            break
        mid = frame_start + frame_len // 2

        for fname in ["F1", "F2", "F3", "F4"]:
            f_freq = formant_tracks[fname][mid]
            bw = bw_tracks[fname][mid] if fname in bw_tracks else 100.0
            if bw <= 0:
                bw = 100.0
            if f_freq <= 0:
                continue
            b, a = _resonator_coeffs(f_freq, bw, SR)
            zi = resonator_state.get(fname, np.zeros(len(a) - 1))
            frame_source = source[frame_start:frame_end]
            out, zi_new = _lfilter_safe(b, a, frame_source, zi)
            resonator_state[fname] = zi_new
            output[frame_start:frame_end] += out * float(formant_gains.get(fname, 1.0))

    # Radiation
    output = np.diff(output, prepend=output[0])

    # Optional extra high-frequency roll-off (population-lens lever). Zero-phase one-pole low
    # pass: the accepted voice sits ~5 dB/oct darker than this one on the same words.
    if overrides.get("extra_tilt_hz"):
        from scipy.signal import butter, filtfilt
        fc = float(overrides["extra_tilt_hz"])
        b, a = butter(1, min(max(fc, 200.0), 0.45 * SR) / (SR / 2), btype="low")
        output = filtfilt(b, a, output)

    # ── Post-stage (as tracks, not post-processing) ──────────────────

    # 1. Fixed tilt (not re-fitted per signal)
    output = apply_fixed_tilt(output, SR)

    # 2. Pitch-locked sub-bass (following F0 track), at the genome's
    #    effects.sub_bass.level_db carrier level relative to peak. Read from
    #    the genome here so code and genome cannot drift (Round 13 §2.3).
    #    The gate is smoothed (5 ms) so the purr does not click at segment
    #    boundaries, and phrase pauses stay silent rather than humming.
    sb = dict(genome["effects"]["sub_bass"])  # copy so overrides don't mutate genome
    effect_scale = overrides.get("effect_scale", {})
    if "sub_bass" in effect_scale:
        # Multiply carrier depth: convert to level_db offset.
        scale = float(effect_scale["sub_bass"])
        if scale > 0:
            sb["level_db"] = float(sb["level_db"]) + 20 * np.log10(scale)
    sub = pitch_locked_sub_bass(
        f0_track, SR,
        level_db=float(sb["level_db"]),
        lfo_hz=4.0 if not isinstance(sb.get("lfo_hz"), list) else float(np.mean(sb["lfo_hz"])),
        lfo_depth_pct=float(sb.get("lfo_depth_pct", 0.9)),
        reference_peak=float(np.max(np.abs(output))),
    )
    sub_gate = gaussian_filter1d(voicing_mask.astype(float),
                                 sigma=max(1, int(0.005 * SR)))
    output = output + sub * sub_gate

    # 3. Aperiodicity with voicing mask — targets come from the genome, never a module default
    output = aperiodicity_with_voicing(output, voicing_mask, SR,
                                       targets=aperiodicity_targets_from_genome(genome),
                                       seed=plan.style.seed)

    # 4. Micro-dips at event positions
    for event in plan.events:
        if event.kind == "micro_dip":
            t_sample = int(event.t * SR)
            dur_samples = int(event.duration_ms * SR / 1000)
            start = max(0, t_sample - dur_samples // 2)
            end = min(n_total, t_sample + dur_samples // 2)
            if end > start:
                dip = np.ones(end - start)
                # Cosine dip: 15% amplitude reduction
                window = 0.5 * (1 + np.cos(2 * np.pi * np.arange(end - start) / (end - start)))
                dip = 1.0 - 0.15 * (1 - window)
                output[start:end] = output[start:end] * dip

    # ── Consonant branch ────────────────────────────────────────────────
    # Every consonant is synthesized by its own module and mixed in. The
    # main resonator path above is silent during consonants (source gated
    # to vowels), so nothing masks these.
    next_vowel_formants = {}
    last_vowel_targets = None
    for seg in reversed(plan.segments):
        if seg.kind in ("vowel", "diphthong"):
            last_vowel_targets = dict(seg.targets) if seg.targets else None
        elif seg.kind in CONSONANT_KINDS:
            next_vowel_formants[seg.i] = last_vowel_targets

    for seg in plan.segments:
        if seg.kind not in CONSONANT_KINDS:
            continue
        try:
            cons_audio = synthesize_segment_consonant(
                seg, SR, plan.style.seed + 1000 + seg.i,
                next_formants=next_vowel_formants.get(seg.i),
            )
        except (ValueError, ImportError, KeyError) as exc:
            # Round 13 §2.12: a swallowed failure is the v3/v4 no-op class.
            # Record the drop in provenance so golden checks can assert none.
            plan.provenance.setdefault("dropped_consonants", []).append(
                {"phone": seg.phone, "i": seg.i, "reason": type(exc).__name__})
            cons_audio = None
        if cons_audio is None or len(cons_audio) == 0:
            if "dropped_consonants" not in plan.provenance or \
                    not any(d["i"] == seg.i for d in plan.provenance["dropped_consonants"]):
                plan.provenance.setdefault("dropped_consonants", []).append(
                    {"phone": seg.phone, "i": seg.i, "reason": "empty_audio"})
            continue
        t0_s = int(seg.t0 * SR)
        t1_s = min(t0_s + len(cons_audio), n_total)
        n_cons = t1_s - t0_s
        if n_cons <= 0:
            continue
        output[t0_s:t1_s] += cons_audio[:n_cons] * float(
            overrides.get("consonant_gain", CONSONANT_GAIN))


    # Normalize
    peak = np.max(np.abs(output))
    if peak > 0:
        output = output / peak * 0.5

    output = output[:int(total_duration * SR)]
    return output

# ── Demo ─────────────────────────────────────────────────────────────────

def demo():
    genome_path = os.path.join(os.path.dirname(__file__), "..", "genome", "voice_genome.yaml")
    genome = load_genome(genome_path)

    # v5 = consonant branch wired in (fricatives/nasals/stops/liquids/glides).
    # v3/v4 rendered consonants as neutral vowels, so v5 is the first render
    # where consonants are actually present.
    sentences = [
        "This is the moon.",
        "She sees the sun.",
        "Hello, world!",
        "Narusya speaks with Zarza.",
    ]
    for text in sentences:
        plan = build_plan(text)
        audio = render_plan_v3(plan, genome)
        out_path = os.path.join(os.path.dirname(__file__), "..", "renders", "phase4",
                                text.replace(" ", "_").replace(".", "").replace("!", "")
                                .replace("?", "").lower() + "_v5.wav")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        from scipy.io import wavfile
        wavfile.write(out_path, SR, (audio * 32767).astype(np.int16))
        print(f"Rendered: {out_path} ({len(audio)/SR:.2f}s, {len(plan.segments)} segments, "
              f"{len(plan.f0_anchors)} anchors, {len(plan.events)} events)")


def main():
    parser = argparse.ArgumentParser(description="VOICE prosody + post-stage")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--text", type=str, default="This is the moon.")
    args = parser.parse_args()

    if args.demo:
        demo()
    else:
        genome_path = os.path.join(os.path.dirname(__file__), "..", "genome", "voice_genome.yaml")
        genome = load_genome(genome_path)
        plan = build_plan(args.text)
        audio = render_plan_v3(plan, genome)
        print(f"Rendered {len(audio)} samples ({len(audio)/SR:.2f}s)")


if __name__ == "__main__":
    main()