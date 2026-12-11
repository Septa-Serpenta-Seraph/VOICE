#!/usr/bin/env python3
"""Copy-synth v3 — cascade filter bank instead of the parallel sum.

Round 25 diagnosis: v2 renders carry the right spectral *content* but through
the wrong *shape*. A leave-one-out band correction rescues 8/8, and the residual
sits in the middle third of the syllable. The measured mechanism was spectral
balance: mean log-mel centroid 6.7 (natural) vs 12.0 (v1) vs 14.9 (v2), i.e. the
plant puts far too much energy in the upper bands because four unity-peak
parallel resonators are summed with gains that are flat in dB.

v2's own numbers cannot separate "wrong EQ" from "wrong topology" — the gains
were chosen by hand. This round asks whether the topology is the cause: replace
the parallel sum with a **cascade**, where the -12 dB/oct rolloff is a property
of pole-only resonators in series rather than of fitted gains, and score with
the instrument that now has a measured floor (dtw_assay_calibration: 7.86/8,
margin p10 +0.51).

Two cascade variants, one change each:
  cascade_poles — classic Klatt cascade: each stage is a 2-pole resonator with
                  no zeros (poles only), normalised to unity at its own peak.
                  The product is a formant envelope; nothing is fitted.
  cascade_bp    — the existing zero-pair bandpass (unity peak) cascaded instead
                  of summed, so the bank shape changes and the section shape
                  does not.

Everything else is held at v2: same LF drive, same noise branch, same
pre-emphasis, same per-frame state carry, same normalisation.

Usage: python3 copy_synth_v3.py
"""
import os, sys, json
import numpy as np
import soundfile as sf
import librosa
from scipy.signal import lfilter
from scipy.ndimage import gaussian_filter1d

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import copy_synth_v2 as cs
from dtw_assay_calibration import dtw_fast, logmel_path, logmel_audio, describe, matrix
from frame_renderer import resonator_coeffs

SR = cs.SR
FRAME = cs.FRAME
WORDS = cs.WORDS
NAT_DIR = cs.NAT_DIR
V2_OUT = cs.OUT
OUT = '/mnt/data/nar-copysynth-v3'


# ---------- filter sections ----------

def pole_coeffs(f_hz, bw_hz, sr=SR):
    """2-pole, no-zero resonator normalised to unity gain at its own resonance.

    H(z) = g / (1 - 2 r cos(w0) z^-1 + r^2 z^-2)
    Normalising by |denominator(w0)| keeps the poles (and therefore the
    -12 dB/oct skirt) and only removes a scalar, so the cascade still has the
    rolloff physics instead of a gain recipe.
    """
    w0 = 2 * np.pi * f_hz / sr
    r = np.exp(-np.pi * bw_hz / sr)
    a = [1.0, -2 * r * np.cos(w0), r ** 2]
    den = 1.0 - 2 * r * np.cos(w0) * np.exp(-1j * w0) + r ** 2 * np.exp(-2j * w0)
    g = 1.0 / abs(den)
    return [g], a


# ---------- drive (identical to v2) ----------

def build_drive(wav):
    y, sr = sf.read(wav)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        sr = SR
    times, f0, ft, F, BW = cs.analyze(y, sr)
    n = len(y)
    t = np.arange(n) / sr
    f0_track = np.interp(t, times, f0)
    ftr = [np.interp(t, ft, F[:, k]) for k in range(4)]
    btr = [np.interp(t, ft, BW[:, k]) for k in range(4)]
    for k in range(4):
        last = 500 * (k + 1)
        col = ftr[k]
        for i in range(n):
            if col[i] <= 0:
                col[i] = last
            else:
                last = col[i]

    voiced = (f0_track > 0).astype(float)
    vmask = gaussian_filter1d(voiced, sigma=max(1, int(0.004 * sr)))

    rng = np.random.default_rng(42)
    source = np.zeros(n)
    ps = {"pos_in_cycle": 0.0}
    for fs in range(0, n, FRAME):
        fe = min(fs + FRAME, n)
        fl = fe - fs
        mid = fs + fl // 2
        f0hz = max(75.0, min(600.0, f0_track[mid]))
        fr, ps = cs.lf_source_frame(f0hz, 1.25, fl, ps, sr, 0.7, rng)
        source[fs:fe] = fr

    wins = max(1, int(0.02 * sr))
    nat_rms = np.array([np.sqrt(np.mean(y[i:i + wins] ** 2) + 1e-12)
                        for i in range(0, n, wins)])
    noise = rng.standard_normal(n)
    noise_env = np.repeat(nat_rms, wins)[:n]
    source = source * vmask + noise * noise_env * (1.0 - vmask) * 0.08
    return y, source, ftr, btr, sr


# ---------- banks ----------

def render_bank(source, ftr, btr, sr, bank, out):
    n = len(source)
    output = np.zeros(n)
    if bank == 'cascade_poles':
        state = [np.zeros(2) for _ in range(4)]
        for fs in range(0, n, FRAME):
            fe = min(fs + FRAME, n)
            fl = fe - fs
            if fl == 0:
                break
            mid = fs + fl // 2
            seg = source[fs:fe]
            for k in range(4):
                f_freq = ftr[k][mid]
                bw = max(40.0, min(400.0, btr[k][mid]))
                if f_freq <= 0:
                    continue
                b, a = pole_coeffs(f_freq, bw, sr)
                seg, state[k] = lfilter(b, a, seg, zi=state[k])
            output[fs:fe] = seg
    elif bank == 'cascade_bp':
        state = [np.zeros(2) for _ in range(4)]
        for fs in range(0, n, FRAME):
            fe = min(fs + FRAME, n)
            fl = fe - fs
            if fl == 0:
                break
            mid = fs + fl // 2
            seg = source[fs:fe]
            for k in range(4):
                f_freq = ftr[k][mid]
                bw = max(40.0, min(400.0, btr[k][mid]))
                if f_freq <= 0:
                    continue
                b, a = resonator_coeffs(f_freq, bw, sr)
                seg, state[k] = lfilter(b, a, seg, zi=state[k])
            output[fs:fe] = seg
    else:
        raise ValueError(bank)

    # radiation, identical to v2
    output = lfilter([1.0, -0.97], [1.0], output)
    output = output / (np.max(np.abs(output)) + 1e-12) * 0.5
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sf.write(out, np.clip(output, -1, 1), sr)


# ---------- measurement ----------

def mel_centroid(path):
    """Energy-weighted mel-band centroid, over frames carrying real energy."""
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if np.max(np.abs(y)) > 0:
        y = y / np.max(np.abs(y))
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
    m = librosa.feature.melspectrogram(y=y, sr=16000, n_fft=512, hop_length=80,
                                       n_mels=26, fmax=5500)
    idx = np.arange(1, 27)[:, None]
    tot = m.sum(0)
    live = tot > (tot.max() * 0.01)
    c = (m * idx).sum(0)[live] / tot[live]
    return float(c.mean())


def tilt_matrix(prefixes):
    """Mean (render - natural) 26-band offset per prefix, for tilt comparison."""
    nat = {w: logmel_path(os.path.join(NAT_DIR, f'nat_{w}.wav')) for w in WORDS}
    tilts = {}
    for p in prefixes:
        D = []
        for w in WORDS:
            q = logmel_path(os.path.join(prefix_dir(p), f'{p}_{w}.wav'))
            n = min(len(q), len(nat[w]))
            D.append((q[:n] - nat[w][:n]).mean(axis=0))
        tilts[p] = np.array(D).mean(axis=0)
    return tilts


def prefix_dir(p):
    return V2_OUT if p in ('v1', 'v2') else OUT


def loo_tilt_score(prefix, label):
    """Round-25 instrument: remove one LOO band offset, re-score."""
    nat = {w: logmel_path(os.path.join(NAT_DIR, f'nat_{w}.wav')) for w in WORDS}
    gen = {w: logmel_path(os.path.join(prefix_dir(prefix), f'{prefix}_{w}.wav'))
           for w in WORDS}
    corrected = {}
    for w in WORDS:
        deltas = []
        for k in WORDS:
            if k == w:
                continue
            n = min(len(gen[k]), len(nat[k]))
            deltas.append(gen[k][:n] - nat[k][:n])
        delta = np.concatenate(deltas).mean(axis=0)
        corrected[w] = gen[w] - delta
    ok = 0
    margins = []
    for w in WORDS:
        d = {k: dtw_fast(corrected[w], nat[k]) for k in WORDS}
        best_other = min(v for k, v in d.items() if k != w)
        margins.append(best_other - d[w])
        ok += int(best_other > d[w])
    print(f'  {label:34s} {ok}/8   margin mean {np.mean(margins):+.3f} '
          f'min {np.min(margins):+.3f} max {np.max(margins):+.3f}')
    return ok


def main():
    nat_p = {w: os.path.join(NAT_DIR, f'nat_{w}.wav') for w in WORDS}
    drives = {}
    for w, p in nat_p.items():
        drives[w] = build_drive(p)
        print(f'driven {w}', flush=True)

    for bank in ('cascade_poles', 'cascade_bp'):
        for w in WORDS:
            y, source, ftr, btr, sr = drives[w]
            render_bank(source, ftr, btr, sr, bank, f'{OUT}/{bank}_{w}.wav')
        print(f'rendered {bank}', flush=True)

    print('\n[spectral centroid, mel band 1-26, energy weighted]')
    rows = []
    for w in WORDS:
        rows.append(('nat', mel_centroid(os.path.join(NAT_DIR, f'nat_{w}.wav'))))
    for p in ('v1', 'v2', 'cascade_poles', 'cascade_bp'):
        for w in WORDS:
            rows.append((p, mel_centroid(os.path.join(prefix_dir(p), f'{p}_{w}.wav'))))
    for p in ('nat', 'v1', 'v2', 'cascade_poles', 'cascade_bp'):
        vals = [v for k, v in rows if k == p]
        print(f'  {p:14s} mean {np.mean(vals):6.2f}   values '
              f'{", ".join(f"{v:.1f}" for v in vals)}')

    nat = {w: logmel_path(os.path.join(NAT_DIR, f'nat_{w}.wav')) for w in WORDS}
    print('\n[calibrated whole-syllable DTW — floor 7.86/8, margin p10 +0.51]')
    res = {}
    for p in ('v1', 'v2', 'cascade_poles', 'cascade_bp'):
        gen = {w: logmel_path(os.path.join(prefix_dir(p), f'{p}_{w}.wav')) for w in WORDS}
        res[p] = describe(matrix(gen, nat, dtw_fast), f'{p}')

    print('\n[LOO band correction — does the tilt patch still help?]')
    for p in ('v2', 'cascade_poles', 'cascade_bp'):
        loo_tilt_score(p, f'{p} + LOO tilt')

    print('\n[mean render-natural band offset, 26 numbers]')
    tilts = tilt_matrix(('v2', 'cascade_poles', 'cascade_bp'))
    for p, v in tilts.items():
        print(f'  {p:14s} ' + ' '.join(f'{x:+.1f}' for x in v))
        print(f'  {"":14s} norm {np.linalg.norm(v):.2f}  '
              f'low-band(1-8) {v[:8].mean():+.2f}  high-band(19-26) {v[18:].mean():+.2f}')
    a, b = tilts['v2'], tilts['cascade_poles']
    cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
    print(f'  cos(v2 tilt, cascade tilt) = {cos:+.3f}')

    payload = dict(results=res, tilts={k: v.tolist() for k, v in tilts.items()})
    with open(os.path.join(OUT, 'v3_results.json'), 'w') as f:
        json.dump(payload, f, indent=2)
    print(f'\nwrote {OUT}/v3_results.json')


if __name__ == '__main__':
    main()
