#!/usr/bin/env python3
"""Known-answer test for formant estimation, four variants, on the genome's own
synthesized vowels (designed F1/F2/F3 are known from vowel_grid).

Why: envelope_fit_probe.py pinned every pole at the 4800 Hz ceiling. Diagnosis:
  (a) unit mismatch -- the cepstral envelope is ln|S| (neper) but it was compared
      against a dB model after multiplying by 4.343 instead of 8.686;
  (b) no source-tilt term -- the glottal source falls ~9 dB/oct, so an all-pole
      model can only chase the slope by sliding poles upward;
  (c) lifter keep=30 at 16 kHz smooths to a ~530 Hz resolution, which erases
      formants closer together than that (F2/F3 ~1 kHz apart is fine, F1 width
      ~100 Hz is not) -- possibly the real killer.

Variants here:
  A  cepstral(keep=30), no tilt, 4 poles, old 4.343 scaling      [the retired one]
  B  cepstral(keep=30), tilt, 4 poles, correct 8.686 scaling
  C  cepstral(keep=80), tilt, 4 poles, correct scaling
  D  cepstral(keep=140), tilt, 5 poles, correct scaling
  E  LPC order 14, root formants (classic tracker, steady-state median)
"""
import json
import numpy as np
import soundfile as sf
import librosa
from scipy.optimize import least_squares

SR = 16000
ROOT = '/home/adora/narusya-voice'
GRID = {
    'i': (300, 2350, 3420), 'ɪ': (430, 1900, 3120), 'e': (550, 1900, 3020),
    'ɛ': (650, 1750, 2970), 'æ': (850, 1650, 2920), 'ɑ': (800, 1150, 2820),
    'ʌ': (620, 1250, 2770), 'ɔ': (550, 950, 2770), 'o': (450, 900, 2720),
    'ʊ': (430, 1050, 2720), 'u': (350, 800, 2670), 'ə': (450, 1500, 2720),
}


def load(path):
    y, sr = sf.read(path)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return y / (np.max(np.abs(y)) + 1e-12)


def envelope_db(y, keep, n=8192):
    a, b = int(0.2 * len(y)), int(0.8 * len(y))
    seg = y[a:b] * np.hanning(b - a)
    S = np.abs(np.fft.rfft(seg, n)) + 1e-12
    f = np.fft.rfftfreq(n, 1 / SR)
    logS = np.log(S)
    ceps = np.fft.irfft(logS)
    ceps[keep:-keep] = 0
    logenv = np.fft.rfft(ceps).real
    return f, logenv * 20 / np.log(10)


def pole_db(params, f, npoles):
    out = np.zeros_like(f)
    for k in range(npoles):
        F, B = params[2 * k], params[2 * k + 1]
        r = (1 - (f / F) ** 2) ** 2 + (f / (F * B)) ** 2
        out += -10 * np.log10(r + 1e-12)
    return out


def fit_env(y, npoles, keep, tilt_on, scale, inits):
    f, env = envelope_db(y, keep)
    band = (f > 150) & (f < 4200)
    fb, eb = f[band], env[band]
    # equal weight per octave: resample onto log grid
    lo, hi = np.log2(150), np.log2(4200)
    grid_f = 2 ** np.linspace(lo, hi, 220)
    eb = np.interp(grid_f, fb, eb)
    if scale != 8.686:
        eb = eb * (scale / 8.686)  # reproduce the old ln->dB factor-2 error
    fref = 1000.0
    np_ = npoles
    lb = [(-300.0)] + ([-40.0] if tilt_on else []) + [150, 0.02] * np_
    ub = [300.0] + ([10.0] if tilt_on else []) + [4200, 0.5] * np_
    best = None
    lo_arr, hi_arr = np.array(lb), np.array(ub)
    for init in inits:
        p0 = [float(np.mean(eb))] + ([-9.0] if tilt_on else [])
        for F in init:
            p0 += [F, 0.12]
        p0 = np.clip(np.array(p0, dtype=float), lo_arr + 1e-6, hi_arr - 1e-6)

        def resid(p):
            g = p[0]
            i = 1
            m = g + np.zeros_like(grid_f)
            if tilt_on:
                m = m + p[1] * (np.log2(grid_f / fref))
                i = 2
            m = m + pole_db(p[i:], grid_f, np_)
            return m - eb

        r = least_squares(resid, p0, bounds=(lb, ub), max_nfev=400)
        rms = float(np.sqrt(np.mean(r.fun ** 2)))
        if best is None or rms < best[1]:
            best = (r.x, rms, tilt_on and r.x[1])
    p, rms, tilt = best
    i = 1 + (1 if tilt_on else 0)
    poles = []
    for k in range(np_):
        F, B = p[i + 2 * k], p[i + 2 * k + 1]
        poles.append((float(F), float(B * F)))  # F, bandwidth Hz
    poles.sort()
    return [round(x[0]) for x in poles[:3]], rms, tilt


def lpc_formants(y, order=14, nfft=512, hop=128):
    a, b = int(0.2 * len(y)), int(0.8 * len(y))
    seg = y[a:b]
    frames = librosa.util.frame(seg, frame_length=nfft, hop_length=hop).T
    est = []
    for fr in frames:
        if np.sqrt(np.mean(fr ** 2)) < 1e-3:
            continue
        w = fr * np.hamming(len(fr))
        try:
            coef = librosa.lpc(w, order=order)
        except Exception:
            continue
        roots = np.roots(coef)
        roots = roots[np.imag(roots) >= 0]
        ang = np.arctan2(np.imag(roots), np.real(roots))
        freqs = ang / (2 * np.pi) * SR
        bws = -0.5 * (SR / np.pi) * np.log(np.abs(roots) + 1e-12)
        sel = (freqs > 90) & (freqs < 4800) & (bws < 800)
        fs = np.sort(freqs[sel])
        if len(fs) >= 3:
            est.append(fs[:3])
    if not est:
        return [], None
    return [round(float(np.median(np.array(est)[:, k]))) for k in range(3)], len(est)


INITS = [
    [300, 2300, 3300, 4300],
    [600, 1500, 2600, 3900],
    [850, 1100, 2800, 4000],
]
INITS5 = [init[:-1] + [init[-1], 4500] for init in INITS]

VARIANTS = [
    ('A keep30 notilt 4p scale4.343', dict(npoles=4, keep=30, tilt_on=False, scale=4.343)),
    ('B keep30 tilt 4p', dict(npoles=4, keep=30, tilt_on=True, scale=8.686)),
    ('C keep80 tilt 4p', dict(npoles=4, keep=80, tilt_on=True, scale=8.686)),
    ('D keep140 tilt 5p', dict(npoles=5, keep=140, tilt_on=True, scale=8.686)),
]

results = {}
for label, cfg in VARIANTS:
    errs = []
    rows = []
    for v, truth in GRID.items():
        y = load(f'{ROOT}/renders/phase1_synthetic/{v}.wav')
        inits = INITS5 if cfg['npoles'] == 5 else INITS
        peaks, rms, tilt = fit_env(y, inits=inits, **cfg)
        if len(peaks) >= 3:
            e = [abs(peaks[k] - truth[k]) / truth[k] * 100 for k in range(3)]
            errs.extend(e)
        else:
            e = [np.nan] * 3
        rows.append((v, truth, peaks, [round(x, 1) for x in e], round(rms, 1),
                     None if tilt is None else round(tilt, 1)))
    results[label] = dict(mae=float(np.nanmean(errs)), rows=rows)
    print(f'=== {label}:  mean |err| = {np.nanmean(errs):.1f}%')
    for v, truth, peaks, e, rms, tilt in rows:
        print(f'  {v:3s} truth {truth}  fit {peaks}  err {e}  res {rms} dB  tilt {tilt}')

print()
print('=== E LPC order 14 (steady-state median)')
errs = []
rows = []
for v, truth in GRID.items():
    y = load(f'{ROOT}/renders/phase1_synthetic/{v}.wav')
    peaks, nfr = lpc_formants(y)
    if len(peaks) >= 3:
        e = [abs(peaks[k] - truth[k]) / truth[k] * 100 for k in range(3)]
        errs.extend(e)
        rows.append((v, truth, peaks, [round(x, 1) for x in e], nfr))
    else:
        rows.append((v, truth, peaks, None, nfr))
print(f'  mean |err| = {np.nanmean(errs):.1f}% over {len(rows)} vowels')
for v, truth, peaks, e, nfr in rows:
    print(f'  {v:3s} truth {truth}  fit {peaks}  err {e}  frames {nfr}')
results['E lpc14'] = dict(mae=float(np.nanmean(errs)),
                          rows=[(v, list(t), list(p), e, None, None) for v, t, p, e, n in rows])

with open(f'{ROOT}/analysis/formant_known_answer_report.json', 'w') as fh:
    json.dump({k: {'mae_pct': v['mae'],
                   'rows': [list(map(str, r)) for r in v['rows']]}
               for k, v in results.items()}, fh, indent=1, ensure_ascii=False)
print('\nwrote formant_known_answer_report.json')
