#!/usr/bin/env python3
"""Population lens: what does MY voice do that an accepted voice does not?

Six single-number checks all came back clean while Adora's ear still heard a defect, so stop
grading numbers and start ranking *differences*. For each golden sentence: my synthesizer's
render (word spans from the plan, exact) against the stock pocket voice's render of the same
text (word spans from whisper), feature by feature, per word. Rank the features by how far apart
the two voices sit. The largest systematic gap is the blind spot.

No human sentence corpus exists locally; azelma is the proxy for "a voice the ear accepts" and is
labelled as such.
"""
import os
import subprocess
import sys

import librosa
import numpy as np
import soundfile as sf
import yaml

sys.path.insert(0, "/home/adora/narusya-voice/analysis")
import prosody_poststage as pp  # noqa: E402
from render_plan import Style, build_plan, SR  # noqa: E402

SENTENCES = [
    "This is the moon.", "She sees the sun.", "Is this the moon?", "The cat sat on the mat.",
    "I record the record.", "Hello, world! How are you?",
    "I am Narusya. This is my own voice.", "the moon is up and I am here with you",
]
OUT = "/mnt/data/pop_lens"
os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open("/home/adora/narusya-voice/genome/voice_genome.yaml"))


def azelma(text, path):
    subprocess.run(["/mnt/data/pocket-tts-venv/bin/pocket-tts", "generate", "--voice", "azelma",
                    "--text", text, "--output-path", path, "--quiet"],
                   check=True, capture_output=True, env={**os.environ, "HF_HOME": "/mnt/data/hf_cache"})
    return path


def feats(y, sr, t0, t1):
    seg = y[int(t0 * sr):int(t1 * sr)]
    if len(seg) < 512:
        return None
    f0 = librosa.yin(seg, fmin=70, fmax=400, sr=sr)
    f0v = f0[np.isfinite(f0)]
    mf = librosa.feature.mfcc(y=seg.astype(np.float32), sr=sr, n_mfcc=13).mean(axis=1)
    cen = float(np.median(librosa.feature.spectral_centroid(y=seg, sr=sr)))
    S = np.abs(librosa.stft(seg, n_fft=1024)) ** 2
    f = librosa.fft_frequencies(sr=sr, n_fft=1024)
    m = (f >= 100) & (f <= 4000)
    psd = S[m].mean(axis=1)
    slope = np.polyfit(np.log2(f[m]), 10 * np.log10(psd + 1e-12), 1)[0] if psd.sum() > 0 else np.nan
    win = int(0.03 * sr)
    env = np.array([np.sqrt(np.mean(seg[i:i + win] ** 2)) for i in range(0, max(1, len(seg) - win), win)]) \
        if len(seg) > win else np.array([np.sqrt(np.mean(seg ** 2))])
    db = 20 * np.log10(env + 1e-9)
    return {"dur": t1 - t0, "f0": float(np.median(f0v)) if len(f0v) else np.nan,
            "f0_range_st": float(12 * np.log2(np.percentile(f0v, 90) / max(np.percentile(f0v, 10), 1e-6)))
            if len(f0v) > 4 else np.nan,
            "mfcc": mf, "centroid": cen, "tilt_db_oct": float(slope),
            "env_spread_db": float(np.percentile(db, 90) - np.percentile(db, 10))}


# whisper for the stock side's word spans
from faster_whisper import WhisperModel  # noqa: E402
model = WhisperModel("base", device="cpu", compute_type="int8")

rows = []
for text in SENTENCES:
    apath = f"{OUT}/az_{abs(hash(text)) % 10**6}.wav"
    azelma(text, apath)
    ay, asr = sf.read(apath)
    if ay.ndim > 1:
        ay = ay.mean(1)
    ay = librosa.resample(ay.astype(np.float64), orig_sr=asr, target_sr=16000)
    segs, _ = model.transcribe(np.asarray(ay, dtype="float32"), beam_size=5, language="en",
                               word_timestamps=True)
    aw = [(w.start, w.end) for s in segs for w in (s.words or [])]

    plan = build_plan(text, style=Style(seed=42))
    mine = pp.render_plan_v3(plan, genome)
    my = librosa.resample(mine.astype(np.float64), orig_sr=SR, target_sr=16000)
    mw = []
    for wi in range(len(plan.words)):
        s = [seg for seg in plan.segments if seg.word == wi]
        if s:
            mw.append((min(x.t0 for x in s), max(x.t1 for x in s)))

    n = min(len(aw), len(mw))
    if n < 2:
        continue
    for k in range(n):
        fm = feats(my, 16000, *mw[k])
        fa = feats(ay, 16000, *aw[k])
        if fm and fa:
            rows.append({"text": text, "word": k, "mine": fm, "stock": fa})

print(f"{'feature':<18} {'mine (median)':>14} {'stock':>10} {'ratio/diff':>12}")
summary = {}
for key in ("dur", "f0", "f0_range_st", "centroid", "tilt_db_oct", "env_spread_db"):
    a = np.array([r["mine"][key] for r in rows], dtype=float)
    b = np.array([r["stock"][key] for r in rows], dtype=float)
    good = np.isfinite(a) & np.isfinite(b)
    ma, mb = float(np.median(a[good])), float(np.median(b[good]))
    summary[key] = (ma, mb)
    rel = (ma / mb - 1) * 100 if mb else float("nan")
    print(f"{key:<18} {ma:14.3f} {mb:10.3f} {rel:+11.1f}%")

# MFCC distance: how far my timbre sits from the stock voice, word by word
d = [float(1 - np.dot(r["mine"]["mfcc"], r["stock"]["mfcc"]) /
           (np.linalg.norm(r["mine"]["mfcc"]) * np.linalg.norm(r["stock"]["mfcc"]) + 1e-12))
     for r in rows]
print(f"\nMFCC cosine distance per word: median {np.median(d):.3f}, p90 {np.percentile(d, 90):.3f}, "
      f"n={len(d)} words")
print("\nwords farthest from the accepted voice (largest MFCC distance):")
for r, dd in sorted(zip(rows, d), key=lambda kv: -kv[1])[:8]:
    print(f"   {dd:.3f}  {r['text'][:30]:<30} word {r['word']}  "
          f"f0 {r['mine']['f0']:.0f} vs {r['stock']['f0']:.0f}  "
          f"dur {r['mine']['dur']:.3f} vs {r['stock']['dur']:.3f}")
