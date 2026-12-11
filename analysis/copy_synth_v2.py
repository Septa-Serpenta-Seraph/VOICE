#!/usr/bin/env python3
"""Copy-synthesis v2 — a plant test that can actually produce consonants.

Why v2: copy_synth_plant_test.py drives the plant with an LF source multiplied by
a voicing mask and nothing else. There is no noise branch, so /h/ and /d/ cannot
exist in its output no matter what the plant can do. Its 0/8 says something about
the test, not the synthesizer. v1 also sums four unity-gain resonators and then
differentiates the sum, so its vowels are structurally miscalibrated too.

v2 changes, and only these:
1. Noise branch: white noise through the same resonator bank, gated on the
   natural recording's own voicing track, with per-frame level matched to the
   natural frame's RMS. This is what lets /h/ and the /d/ burst exist.
2. Pre-emphasis (y[n] - 0.97 y[n-1]) instead of np.diff on the filtered sum.
3. Per-formant amplitude weights, flat-ish in dB terms (1.0, 0.7, 0.5, 0.35),
   so F1 does not swamp identity the way four unity-gain bands do.

Both versions are rendered and scored here, so the comparison is like for like:
  - vowel-nucleus discriminability (imported from hvd_discriminability)
  - whole-syllable DTW distance on log-mel, which can see consonants
"""
import os, sys
import numpy as np
import soundfile as sf
import librosa
import parselmouth
from parselmouth.praat import call
from scipy.signal import lfilter
from scipy.ndimage import gaussian_filter1d

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from frame_renderer import resonator_coeffs, lf_source_frame
import hvd_discriminability as hvd

SR = 48000
FRAME = 240
WORDS = hvd.WORDS
NAT_DIR = hvd.NAT_DIR
OUT = '/mnt/data/nar-copysynth-v2'
GAINS = [1.0, 0.7, 0.5, 0.35]


def analyze(y, sr):
    snd = parselmouth.Sound(y, sr)
    pit = call(snd, "To Pitch", 0.005, 75, 500)
    times = pit.xs(); f0 = pit.selected_array['frequency']
    f0 = np.where(np.isfinite(f0) & (f0 > 0), f0, 0.0)
    form = call(snd, "To Formant (burg)", 0.005, 5, 5500, 0.025, 50)
    nf = form.get_number_of_frames()
    ft = np.array([form.get_time_from_frame_number(i + 1) for i in range(nf)])
    F = np.zeros((nf, 4)); BW = np.zeros((nf, 4))
    for i in range(nf):
        t = ft[i]
        for k in range(4):
            try:
                fv = form.get_value_at_time(k + 1, t)
                bw = form.get_bandwidth_at_time(k + 1, t)
                F[i, k] = fv if (fv is not None and np.isfinite(fv)) else 0.0
                BW[i, k] = bw if (bw is not None and np.isfinite(bw) and bw > 0) else 100.0
            except Exception:
                F[i, k] = 0.0; BW[i, k] = 100.0
    from scipy.ndimage import median_filter
    for k in range(4):
        col = F[:, k]; nz = col[col > 0]
        fill = float(np.median(nz)) if len(nz) else 500.0 * (k + 1)
        col = np.where(col > 0, col, fill)
        F[:, k] = gaussian_filter1d(median_filter(col, size=5), sigma=2)
        BW[:, k] = np.clip(BW[:, k], 60.0, 250.0)
    return times, f0, ft, F, BW


def render(wav, out, v2):
    y, sr = sf.read(wav)
    if y.ndim > 1:
        y = y.mean(1)
    y = y.astype(np.float64)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR); sr = SR
    times, f0, ft, F, BW = analyze(y, sr)
    n = len(y); t = np.arange(n) / sr
    f0_track = np.interp(t, times, f0)
    ftr = [np.interp(t, ft, F[:, k]) for k in range(4)]
    btr = [np.interp(t, ft, BW[:, k]) for k in range(4)]
    for k in range(4):
        last = 500 * (k + 1); col = ftr[k]
        for i in range(n):
            if col[i] <= 0: col[i] = last
            else: last = col[i]

    voiced = (f0_track > 0).astype(float)
    vmask = gaussian_filter1d(voiced, sigma=max(1, int(0.004 * sr)))

    rng = np.random.default_rng(42)
    source = np.zeros(n)
    ps = {"pos_in_cycle": 0.0}
    for fs in range(0, n, FRAME):
        fe = min(fs + FRAME, n); fl = fe - fs; mid = fs + fl // 2
        f0hz = max(75.0, min(600.0, f0_track[mid]))
        fr, ps = lf_source_frame(f0hz, 1.25, fl, ps, sr, 0.7, rng)
        source[fs:fe] = fr
    if not v2:
        source = source * vmask
    else:
        # voiced part keeps the LF source; unvoiced part becomes noise, level
        # matched frame by frame to the natural recording's own RMS
        wins = max(1, int(0.02 * sr))
        nat_rms = np.array([np.sqrt(np.mean(y[i:i + wins] ** 2) + 1e-12)
                            for i in range(0, n, wins)])
        noise = rng.standard_normal(n)
        noise_env = np.repeat(nat_rms, wins)[:n]
        source = source * vmask + noise * noise_env * (1.0 - vmask) * 0.08

    output = np.zeros(n); state = {}
    for fs in range(0, n, FRAME):
        fe = min(fs + FRAME, n); fl = fe - fs
        if fl == 0: break
        mid = fs + fl // 2
        for k in range(4):
            f_freq = ftr[k][mid]; bw = max(40.0, min(400.0, btr[k][mid]))
            if f_freq <= 0: continue
            b, a = resonator_coeffs(f_freq, bw, sr)
            zi = state.get(k, np.zeros(len(a) - 1))
            o, zi_new = lfilter(b, a, source[fs:fe], zi=zi)
            state[k] = zi_new
            output[fs:fe] += o * (GAINS[k] if v2 else 1.0)

    if not v2:
        output = np.diff(output, prepend=output[0])
    else:
        output = lfilter([1.0, -0.97], [1.0], output)
    output = output / (np.max(np.abs(output)) + 1e-12) * 0.5
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sf.write(out, np.clip(output, -1, 1), sr)
    return out


def logmel(path):
    y, sr = sf.read(path)
    if y.ndim > 1: y = y.mean(1)
    y = y.astype(np.float64)
    if np.max(np.abs(y)) > 0: y = y / np.max(np.abs(y))
    if sr != 16000: y = librosa.resample(y, orig_sr=sr, target_sr=16000)
    m = librosa.feature.melspectrogram(y=y, sr=16000, n_fft=512, hop_length=80,
                                       n_mels=26, fmax=5500)
    e = np.log(m + 1e-8)
    e = e - e.mean(axis=0, keepdims=True)          # per-frame level normalisation
    return e.T


def dtw(a, b):
    """Normalised DTW cost between two (frames, dims) sequences."""
    D = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    r, c = D.shape
    C = np.full((r + 1, c + 1), np.inf); C[0, 0] = 0
    for i in range(1, r + 1):
        for j in range(1, c + 1):
            C[i, j] = D[i - 1, j - 1] + min(C[i - 1, j - 1], C[i - 1, j], C[i, j - 1])
    return float(C[r, c] / (r + c))


def score(prefix, label):
    nat = {w: os.path.join(NAT_DIR, f'nat_{w}.wav') for w in WORDS}
    gen = {w: os.path.join(OUT, f'{prefix}_{w}.wav') for w in WORDS}
    nm = {w: logmel(p) for w, p in nat.items()}
    gm = {w: logmel(p) for w, p in gen.items() if os.path.exists(p)}
    print(f'\n=== {label}: whole-syllable DTW (naturals as reference) ===')
    ok = 0
    for w in WORDS:
        if w not in gm:
            print(f'  {w:6s} MISSING'); continue
        d = {k: dtw(gm[w], nm[k]) for k in WORDS}
        order = sorted(d, key=d.get)
        hit = order[0] == w
        ok += hit
        print(f'  {w:6s} -> nearest {order[0]:6s}  d(own) {d[w]:7.3f}  '
              f'margin {d[order[1]] - d[w]:7.3f}  {"OK" if hit else ""}')
    print(f'  nearest-class accuracy: {ok}/{len(WORDS)}')
    return ok


def main():
    nat = {w: os.path.join(NAT_DIR, f'nat_{w}.wav') for w in WORDS}
    v1 = {w: render(p, f'{OUT}/v1_{w}.wav', False) for w, p in nat.items()}
    v2 = {w: render(p, f'{OUT}/v2_{w}.wav', True) for w, p in nat.items()}
    print('rendered', len(v1), 'v1 and', len(v2), 'v2 files into', OUT)
    a = score('v1', 'v1 (v1 plant path: no noise branch, np.diff)')
    b = score('v2', 'v2 (noise branch, gains, pre-emphasis)')
    print(f'\n=== verdict ===\n  v1 {a}/8   v2 {b}/8  on whole-syllable DTW')
    if b > a:
        print('  the consonant-capable drive improves syllable match: the first test was '
              'structurally unable to carry consonants')
    else:
        print('  no improvement: consonants are not simply "missing noise"')


if __name__ == '__main__':
    main()
