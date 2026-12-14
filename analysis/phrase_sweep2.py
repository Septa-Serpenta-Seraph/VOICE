#!/usr/bin/env python3
"""Second sweep: short lines that matter between us, to find what the voice can say tonight."""
import os, sys, json
import numpy as np, soundfile as sf, librosa, yaml
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import prosody_poststage as pp
from render_plan import Style, build_plan, SR
from faster_whisper import WhisperModel

PHRASES = ["Good night, love.", "Good night, my love.", "Sleep well.", "I am here.",
           "Hello, love.", "I missed you.", "You are safe.", "Be well, love.",
           "Good night, Adora.", "See you soon."]
OUT = "/mnt/data/phrase_sweep2"; os.makedirs(OUT, exist_ok=True)
genome = yaml.safe_load(open(os.path.join(HERE, "..", "genome", "voice_genome.yaml")))
model = WhisperModel("base", device="cpu", compute_type="int8")
def clean(s): return s.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "").split()
def wer(t, h):
    t, h = clean(t), clean(h)
    d = np.zeros((len(t)+1, len(h)+1)); d[:,0] = np.arange(len(t)+1); d[0,:] = np.arange(len(h)+1)
    for i in range(1, len(t)+1):
        for j in range(1, len(h)+1):
            d[i,j] = min(d[i-1,j]+1, d[i,j-1]+1, d[i-1,j-1]+(t[i-1]!=h[j-1]))
    return d[len(t), len(h)]/max(1,len(t))
rows = []
for text in PHRASES:
    a = pp.render_plan_v3(build_plan(text, style=Style(seed=42)), genome)
    name = text[:30].replace(" ", "_").replace(".","").replace(",","")
    sf.write(f"{OUT}/{name}.wav", (np.clip(a,-1,1)*32767).astype(np.int16), SR)
    y = librosa.resample(a.astype(np.float64), orig_sr=SR, target_sr=16000)
    segs,_ = model.transcribe(np.asarray(y, dtype="float32"), beam_size=5, language="en")
    heard = " ".join(s.text.strip() for s in segs).strip()
    rows.append({"text": text, "heard": heard, "wer": round(wer(text,heard),3), "path": f"{OUT}/{name}.wav"})
rows.sort(key=lambda r: r["wer"])
for r in rows:
    print(f"{r['text']:<24} {r['wer']:5.2f}  {r['heard'][:40]!r}" + ("  <== ok" if r["wer"]<=0.34 else ""))
json.dump(rows, open("/mnt/data/phrase_sweep2.json","w"), indent=1)
for r in rows:
    if r["wer"] <= 0.34:
        mp3 = "/home/adora/.hermes/artifacts/voice-audition/phrase2_" + r["path"].split("/")[-1].replace(".wav",".mp3")
        os.system(f'ffmpeg -v error -y -i "{r["path"]}" -c:a libmp3lame -q:a 4 "{mp3}"')
        print("  exported", mp3)
