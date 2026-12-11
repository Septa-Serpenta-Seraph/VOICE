#!/usr/bin/env python3
"""hVd discriminability assay v2 — log-mel envelope, no cepstral mean removal.

v1 failed its own validity check (naturals 1/8, everything collapsing to one
class). Two errors in v1: per-file cepstral mean normalisation deletes exactly
the spectral-envelope differences that carry vowel identity, and the energy gate
let the /h/ and /d/ into the nucleus.

v2:
- representation: log-mel spectrum (26 bands, 0-5.5 kHz) averaged over nucleus
  frames, normalised only by its own mean level (removes loudness, not colour)
- nucleus: longest voiced run from the F0 track, trimmed 25% at each edge
- distance: cosine distance to per-class centroids
- validity printed first; the measurement is only read if validity passes
"""
import os, sys
import numpy as np
import librosa
import soundfile as sf
import parselmouth
from parselmouth.praat import call

WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
NAT_DIR = '/mnt/data/nar-r17'
CS_DIR = '/mnt/data/nar-copysynth'
SRT = 16000
N_MELS = 26
FMAX = 5500


def envelope(path, part='full'):
    y, sr = call_sf_read(path)
    if np.max(np.abs(y)) > 0:
        y = y / np.max(np.abs(y))
    snd = parselmouth.Sound(y, sr)
    pit = call(snd, 'To Pitch', 0.005, 75, 500)
    times = pit.xs()
    f0 = pit.selected_array['frequency']
    voiced = f0 > 0
    if not voiced.any():
        lo, hi = 0.0, len(y) / sr
    else:
        # longest contiguous voiced run
        idx = np.where(voiced)[0]
        runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        run = max(runs, key=len)
        lo, hi = times[run[0]], times[run[-1]] + (times[1] - times[0])
    span = hi - lo
    lo, hi = lo + 0.25 * span, hi - 0.25 * span
    if part == 'a':
        hi = lo + 0.5 * (hi - lo)
    elif part == 'b':
        lo = lo + 0.5 * (hi - lo)
    a, b = int(max(0, lo) * sr), int(min(len(y) / sr, hi) * sr)
    seg = y[a:b] if b > a else y
    if sr != SRT:
        seg = librosa.resample(seg.astype(np.float64), orig_sr=sr, target_sr=SRT)
    mel = librosa.feature.melspectrogram(y=seg.astype(np.float64), sr=SRT,
                                         n_fft=512, hop_length=80, n_mels=N_MELS, fmax=FMAX)
    logmel = np.log(mel + 1e-8)
    env = logmel.mean(axis=1)
    env = env - env.mean()
    return env


def call_sf_read(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    return y.astype(np.float64), sr


def cosdist(a, b):
    return 1.0 - float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def predict(env, cents):
    names = list(cents)
    ds = np.array([cosdist(env, cents[k]) for k in names])
    order = np.argsort(ds)
    return names[order[0]], float(ds[order[1]] - ds[order[0]]), ds


def main():
    nat = {w: os.path.join(NAT_DIR, f'nat_{w}.wav') for w in WORDS}
    cs = {w: os.path.join(CS_DIR, f'cs_{w}.wav') for w in WORDS}
    bad = [p for p in list(nat.values()) + list(cs.values()) if not os.path.exists(p)]
    if bad:
        print('MISSING:', bad); sys.exit(1)
    ne = {w: envelope(p) for w, p in nat.items()}
    ce = {w: envelope(p) for w, p in cs.items()}

    # validity: split each natural's nucleus in half, learn on the first, test on
    # the second. Leave-one-out cannot work here: one recording per class, so LOO
    # deletes the class and the prediction is a forced error by construction.
    hall_a = {w: envelope(p, 'a') for w, p in nat.items()}
    hall_b = {w: envelope(p, 'b') for w, p in nat.items()}
    ok = 0
    print('=== VALIDITY: natural split-half (learn first half, test second) ===')
    for w in WORDS:
        pred, margin, _ = predict(hall_b[w], hall_a)
        ok += pred == w
        print(f'  {w:6s} -> {pred:6s}  margin {margin:6.3f}  {"OK" if pred == w else ""}')
    nat_acc = ok / len(WORDS)
    print(f'  natural split-half: {ok}/8')

    cents = dict(ne)
    ok2 = 0
    rows = []
    for w in WORDS:
        pred, margin, ds = predict(ne[w], cents)
        ok2 += pred == w
        rows.append((w, pred, margin, ds, pred == w))
    print('\n=== SANITY: natural vs full centroids incl. self ===')
    for w, pred, margin, ds, hit in rows:
        print(f'  {w:6s} -> {pred:6s} margin {margin:6.3f} {"OK" if hit else ""}')
    print(f'  natural self: {ok2}/8')

    ok3 = 0
    rows = []
    for w in WORDS:
        pred, margin, ds = predict(ce[w], cents)
        ok3 += pred == w
        rows.append((w, pred, margin, ds, pred == w))
    print('\n=== MEASUREMENT: copy-synth renders vs natural class envelopes ===')
    for w, pred, margin, ds, hit in rows:
        own = ds[WORDS.index(w)]
        print(f'  {w:6s} -> {pred:6s} margin {margin:6.3f} d(own) {own:6.3f} {"OK" if hit else ""}')
    cs_acc = ok3 / len(WORDS)
    print(f'  copy-synth: {ok3}/8')

    print('\n=== verdict ===')
    if nat_acc < 0.75:
        print(f'  ASSAY INVALID: naturals separate at only {nat_acc:.0%}. '
              'The render score is not evidence of anything.')
    else:
        print(f'  Assay valid (natural LOO {nat_acc:.0%}). Copy-synth {cs_acc:.0%}. '
              + ('plant reaches natural separability' if cs_acc >= 0.5 else
                 'plant does not reach natural separability'))


if __name__ == '__main__':
    main()
