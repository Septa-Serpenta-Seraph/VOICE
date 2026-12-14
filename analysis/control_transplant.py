#!/usr/bin/env python3
"""Control transplant: my synth, another voice's control.

The question this answers: is this synthesis ENGINE capable of intelligible output when its
control is good, or is the engine itself the ceiling? Take an intelligible voice (the stock
pocket voice), estimate its control trajectory (f0 per frame, formants per frame), and drive MY
synthesizer with those tracks while keeping my consonants, my source and my identity. If the
result is intelligible and my normal render is not, then the control layer is the limiter and a
learned drive is justified. If it is still unintelligible, the engine is the limiter.

This is also the interface a Phase-6 learned drive would use (overrides: f0_track_array,
formant_tracks).
"""
import os
import subprocess
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml
from scipy.signal import find_peaks

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

HOP_MS = 5
OUT = "/mnt/data/transplant"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
model = WhisperModel("base", device="cpu", compute_type="int8")


def azelma(text, path):
    subprocess.run(["/mnt/data/pocket-tts-venv/bin/pocket-tts", "generate", "--voice", "azelma",
                    "--text", text, "--output-path", path, "--quiet"], check=True,
                   capture_output=True, env={**os.environ, "HF_HOME": "/mnt/data/hf_cache"})
    return path


def lpc_env_peaks(frame, sr, order=14, nfft=1024):
    """LPC envelope peaks with a bandwidth window (the validated rules: no |r|>=0.995 cut,
    explicit bandwidth filter 40-1400 Hz)."""
    from scipy.signal import lfilter
    w = frame * np.hanning(len(frame))
    a = librosa.lpc(w, order=order)
    f, h = np.fft.rfftfreq(nfft, 1 / sr), None
    wv, hv = np.fft.rfftfreq(nfft, 1 / sr), None
    z = np.roots(a)
    poles = []
    for p in z:
        if np.imag(p) <= 0:
            continue
        r = np.abs(p)
        if r <= 0 or r >= 0.9995:
            continue
        freq = np.arctan2(np.imag(p), np.real(p)) * sr / (2 * np.pi)
        bw = -np.log(r) * sr / np.pi
        if 40.0 <= bw <= 1400.0 and 150.0 < freq < 5500.0:
            poles.append((freq, bw))
    poles.sort()
    return [p[0] for p in poles]


def estimate_tracks(path, n_total, sr_out=SR):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y16 = librosa.resample(y.astype(np.float64), orig_sr=sr, target_sr=16000)
    f0 = librosa.pyin(y16, fmin=70, fmax=400, sr=16000, frame_length=1024,
                      hop_length=int(16000 * HOP_MS / 1000))[0]
    n_frames = int(np.ceil(n_total / (sr_out * HOP_MS / 1000)))
    f0v = np.nan_to_num(f0, nan=0.0)
    voiced = f0v > 0
    if voiced.any():
        idx = np.arange(len(f0v))
        f0i = np.interp(idx, idx[voiced], f0v[voiced])
    else:
        f0i = np.full(len(f0v), 190.0)
    hop16 = int(16000 * HOP_MS / 1000)
    win16 = int(0.040 * 16000)
    F = {"F1": [], "F2": [], "F3": []}
    last = [500.0, 1500.0, 2500.0]
    for i in range(n_frames):
        a0 = i * hop16
        seg = y16[a0:a0 + win16]
        if len(seg) < win16:
            seg = np.pad(seg, (0, win16 - len(seg)))
        peaks = lpc_env_peaks(seg, 16000)
        pick = []
        for target in (last[0], last[1], last[2]):
            if peaks:
                best = min(peaks, key=lambda f: abs(f - target))
                pick.append(best)
            else:
                pick.append(target)
        if pick[0] > pick[1]:  # keep them ordered
            pick[0], pick[1] = min(pick[0], pick[1]), max(pick[0], pick[1])
        last = pick
        F["F1"].append(pick[0]); F["F2"].append(pick[1]); F["F3"].append(pick[2])
    # upsample the per-frame tracks to per-sample at sr_out
    hz = sr_out * HOP_MS / 1000
    xs = np.arange(n_total) / hz
    out = {}
    for k, v in F.items():
        out[k] = np.interp(xs, np.arange(len(v)), np.array(v))
    f0s = np.interp(xs, np.arange(len(f0i)), f0i)
    voiced_s = np.interp(xs, np.arange(len(f0i)), voiced.astype(float)) > 0.5
    return f0s, out, voiced_s


SENTENCES = ["This is the moon.", "the moon is up and I am here with you"]
rows = []
for text in SENTENCES:
    tgt = azelma(text, f"{OUT}/target_{len(rows)}.wav")
    plan = build_plan(text, style=Style(seed=42))
    mine = pp.render_plan_v3(plan, genome)
    n = len(mine)
    f0s, fmt, voiced = estimate_tracks(tgt, n)
    trans = pp.render_plan_v3(plan, genome, overrides={
        "f0_track_array": f0s,
        "formant_tracks": fmt,
    })
    for tag, audio in (("mine (planner control)", mine), ("transplant (borrowed control)", trans)):
        p = f"{OUT}/{len(rows)}_{tag.split()[0]}.wav"
        sf.write(p, (np.clip(audio, -1, 1) * 32767).astype(np.int16), SR)
        y16 = librosa.resample(audio.astype(np.float64), orig_sr=SR, target_sr=16000)
        segs, _ = model.transcribe(np.asarray(y16, dtype="float32"), beam_size=5, language="en")
        heard = " ".join(s.text.strip() for s in segs).strip()
        rows.append((text, tag, heard))
    # the target itself, for reference
    ty, tsr = sf.read(tgt)
    if ty.ndim > 1:
        ty = ty.mean(1)
    ty = librosa.resample(ty.astype(np.float64), orig_sr=tsr, target_sr=16000)
    segs, _ = model.transcribe(np.asarray(ty, dtype="float32"), beam_size=5, language="en")
    rows.append((text, "target (stock voice)", " ".join(s.text.strip() for s in segs).strip()))

print(f"{'sentence':<40} {'render':<28} heard")
for text, tag, heard in rows:
    print(f"{text[:38]:<40} {tag:<28} {heard[:46]!r}")
print(f"\nfiles in {OUT}/")
