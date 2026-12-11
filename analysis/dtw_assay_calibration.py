#!/usr/bin/env python3
"""Calibration for the whole-syllable DTW assay (copy-synth v2's judge).

The v2 run reported 4/8 (v1) vs 5/8 (v2) with margins of 0.06-0.45, and said
plainly that the assay has no measured ceiling. This script measures one.

Three questions, in order:
  1. Does a vectorised DTW agree with the reference implementation bit for bit?
     (an instrument that disagrees with the old instrument on the same input is
     not an upgrade, it is a rewrite)
  2. What does the assay do on its own reference material — identity and the
     diagonal-vs-off-diagonal effect size?
  3. What is its RESOLUTION FLOOR: perturb the naturals with the kinds of
     variation that real repetitions have (time stretch, pitch shift, noise),
     score them as if they were new tokens, and record the margin distribution.
     A render whose margin sits inside that distribution is not measurably
     better or worse than a slightly different take of the same word.

Only then is 5/8 readable.

Usage: python3 dtw_assay_calibration.py [--json out.json]
"""
import json, os, sys
import numpy as np
import soundfile as sf
import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import copy_synth_v2 as cs

WORDS = cs.WORDS
NAT_DIR = cs.NAT_DIR
CS_OUT = cs.OUT


# ---------- instruments ----------

def logmel_audio(y, sr):
    y = y.astype(np.float64)
    if np.max(np.abs(y)) > 0:
        y = y / np.max(np.abs(y))
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
    m = librosa.feature.melspectrogram(y=y, sr=16000, n_fft=512, hop_length=80,
                                       n_mels=26, fmax=5500)
    e = np.log(m + 1e-8)
    e = e - e.mean(axis=0, keepdims=True)
    return e.T


def logmel_path(p):
    y, sr = sf.read(p)
    if y.ndim > 1:
        y = y.mean(1)
    return logmel_audio(y, sr)


def dtw_ref(a, b):
    """Reference DP (copy_synth_v2.dtw), kept for the agreement check."""
    D = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    r, c = D.shape
    C = np.full((r + 1, c + 1), np.inf); C[0, 0] = 0
    for i in range(1, r + 1):
        for j in range(1, c + 1):
            C[i, j] = D[i - 1, j - 1] + min(C[i - 1, j - 1], C[i - 1, j], C[i, j - 1])
    return float(C[r, c] / (r + c))


def dtw_fast(a, b):
    """Vectorised DP, same definition, same normalisation.

    C[i,j] = D[i-1,j-1] + min(C[i-1,j-1], C[i-1,j], C[i,j-1])
    Unrolled with cumulative sums S and a running minimum, row by row.
    """
    D = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    r, c = D.shape
    C_prev = np.full(c + 1, np.inf); C_prev[0] = 0.0
    for i in range(1, r + 1):
        d = D[i - 1]
        A = D[i - 1] + np.minimum(C_prev[1:], C_prev[:-1])
        S = np.cumsum(d)
        C_cur = np.empty(c + 1)
        C_cur[0] = np.inf
        C_cur[1:] = S + np.minimum.accumulate(A - S)
        C_prev = C_cur
    return float(C_prev[c] / (r + c))


# ---------- perturbation suite ----------

def perturb(y, sr, kind):
    if kind == 'stretch_0.92':
        return librosa.effects.time_stretch(y.astype(np.float32), rate=0.92), sr
    if kind == 'stretch_1.08':
        return librosa.effects.time_stretch(y.astype(np.float32), rate=1.08), sr
    if kind == 'pitch_up_1st':
        return librosa.effects.pitch_shift(y.astype(np.float32), sr=sr, n_steps=1.0), sr
    if kind == 'pitch_dn_1st':
        return librosa.effects.pitch_shift(y.astype(np.float32), sr=sr, n_steps=-1.0), sr
    if kind == 'noise_20dB':
        rms = np.sqrt(np.mean(y ** 2)) + 1e-12
        n = np.random.default_rng(0).normal(0, rms / (10 ** (20 / 20)), len(y))
        return y + n, sr
    if kind == 'noise_10dB':
        rms = np.sqrt(np.mean(y ** 2)) + 1e-12
        n = np.random.default_rng(1).normal(0, rms / (10 ** (10 / 20)), len(y))
        return y + n, sr
    if kind == 'trim_edges_30ms':
        t = int(0.03 * sr)
        return y[t:len(y) - t], sr
    raise ValueError(kind)


PERTURBS = ['stretch_0.92', 'stretch_1.08', 'pitch_up_1st', 'pitch_dn_1st',
            'noise_20dB', 'noise_10dB', 'trim_edges_30ms']


# ---------- scoring ----------

def matrix(q, ref, fn):
    return np.array([[fn(q[w], ref[k]) for k in WORDS] for w in WORDS])


def describe(M, label):
    diag = np.diag(M)
    off = M[~np.eye(len(WORDS), dtype=bool)]
    margins = []
    ok = 0
    for i, w in enumerate(WORDS):
        others = [M[i, j] for j in range(len(WORDS)) if j != i]
        m = min(others) - M[i, i]
        margins.append(m)
        ok += int(m > 0)
    ok = int(ok)
    sd = np.sqrt((off.std(ddof=1) ** 2 + diag.std(ddof=1) ** 2) / 2) + 1e-12
    dprime = (off.mean() - diag.mean()) / sd
    out = dict(label=label, acc=ok, n=len(WORDS),
               diag_mean=float(diag.mean()), off_mean=float(off.mean()),
               dprime=float(dprime),
               margin_mean=float(np.mean(margins)),
               margin_min=float(np.min(margins)),
               margin_max=float(np.max(margins)),
               margins=[float(x) for x in margins])
    print(f"  {label:26s} acc {ok}/{len(WORDS)}  d' {dprime:5.2f}  "
          f"diag {diag.mean():.3f}  off {off.mean():.3f}  "
          f"margin mean {np.mean(margins):+.3f}  min {np.min(margins):+.3f}  max {np.max(margins):+.3f}")
    return out


def main():
    os.makedirs('/home/adora/.hermes/cache/scratch', exist_ok=True)
    nat_p = {w: os.path.join(NAT_DIR, f'nat_{w}.wav') for w in WORDS}

    nat_raw = {}
    for w, p in nat_p.items():
        y, sr = sf.read(p)
        if y.ndim > 1:
            y = y.mean(1)
        nat_raw[w] = (y.astype(np.float64), sr)
    nat = {w: logmel_audio(*nat_raw[w]) for w in WORDS}

    # 1. instrument agreement
    a, b = nat['heed'], nat['hood']
    r_ref = dtw_ref(a, b)
    r_fast = dtw_fast(a, b)
    agree = abs(r_ref - r_fast) < 1e-6
    print(f"[instrument check] ref DTW {r_ref:.6f}  fast DTW {r_fast:.6f}  "
          f"{'AGREE' if agree else 'DISAGREE'}")
    if not agree:
        print('  refusing to publish numbers from a DTW that disagrees with the reference')
        return 1

    results = []

    print('\n[identity] naturals scored against themselves (assay maximum)')
    results.append(describe(matrix(nat, nat, dtw_fast), 'natural identity'))

    for prefix in ('v1', 'v2'):
        gen = {}
        for w in WORDS:
            p = os.path.join(CS_OUT, f'{prefix}_{w}.wav')
            if os.path.exists(p):
                gen[w] = logmel_path(p)
        if len(gen) == len(WORDS):
            print(f'\n[{prefix}]')
            results.append(describe(matrix(gen, nat, dtw_fast), f'{prefix} renders'))
        else:
            print(f'\n[{prefix}] missing renders, skipped')

    print('\n[resolution floor] perturbed naturals scored as new tokens')
    pert_rows = []
    for kind in PERTURBS:
        q = {}
        for w in WORDS:
            y, sr = nat_raw[w]
            yp, srp = perturb(y, sr, kind)
            q[w] = logmel_audio(yp, srp)
        r = describe(matrix(q, nat, dtw_fast), kind)
        r['kind'] = kind
        results.append(r)
        pert_rows.append(r)

    floor = {
        'acc_mean': float(np.mean([r['acc'] for r in pert_rows])),
        'acc_min': int(min(r['acc'] for r in pert_rows)),
        'margin_mean': float(np.mean([r['margin_mean'] for r in pert_rows])),
        'margin_p10': float(np.percentile([m for r in pert_rows for m in r['margins']], 10)),
        'margin_min': float(min(r['margin_min'] for r in pert_rows)),
        'dprime_mean': float(np.mean([r['dprime'] for r in pert_rows])),
    }
    print(f"\n[floor summary] mean acc {floor['acc_mean']:.2f}/8 (worst {floor['acc_min']}/8)  "
          f"margin mean {floor['margin_mean']:+.3f}  p10 {floor['margin_p10']:+.3f}  "
          f"worst {floor['margin_min']:+.3f}  mean d' {floor['dprime_mean']:5.2f}")

    for r in results:
        if r['label'] in ('v1 renders', 'v2 renders'):
            above = sum(m > floor['margin_p10'] for m in r['margins'])
            print(f"  {r['label']}: {above}/{len(WORDS)} margins above the naturals' 10th-percentile margin")

    payload = dict(agree=bool(agree), results=results, floor=floor,
                   ref_dtw=r_ref, fast_dtw=r_fast,
                   words=WORDS, perturb_kinds=PERTURBS)
    out = '/home/adora/.hermes/scratch/dtw_assay_calibration.json'
    if '--json' in sys.argv:
        out = sys.argv[sys.argv.index('--json') + 1]
    with open(out, 'w') as f:
        json.dump(payload, f, indent=2)
    print(f'\nwrote {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
