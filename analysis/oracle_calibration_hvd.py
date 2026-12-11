#!/usr/bin/env python3
"""Oracle calibration for the hVd copy-synthesis assay.

Question: the plant test scored the NATURAL control at 2/8, while STATUS.md
documents natural speech at 6/8 on this same hVd assay. If the control cannot
reach its documented ceiling, the assay is not measuring intelligibility and
the copy-synth verdict is void either way.

This script sweeps oracle settings over the 8 natural recordings and the 8
copy-synth renders, with a fixed target list. Prints heard text + hit counts.
"""
import json, os, subprocess, sys

PY = "/home/adora/.hermes/installs/1efc37992d4f6aa8/environments/ae43a1f538304e5885ddb798ff4235cd/venv/bin/python3"
BASE_GLOB = "/home/adora/.cache/huggingface/hub/models--Systran--faster-whisper-base/snapshots/*"
WORDS = ['heed', 'hid', 'head', 'had', 'hood', 'hud', 'hod', 'whod']
NAT_DIR = '/mnt/data/nar-r17'
CS_DIR = '/mnt/data/nar-copysynth'
PROMPT = "heed hid head had hood hud hod whod"


def run(model_glob, kwargs, paths):
    snippet = f'''
import json, glob
from faster_whisper import WhisperModel
m = glob.glob({model_glob!r})[0]
model = WhisperModel(m, device="cpu", compute_type="int8", local_files_only=True)
kw = {kwargs!r}
out = []
for p in {paths!r}:
    try:
        segs, info = model.transcribe(p, language="en", **kw)
        out.append({{"text": " ".join(s.text.strip() for s in segs),
                    "avg_logprob": getattr(info, "avg_logprob", None),
                    "no_speech": getattr(info, "no_speech_prob", None)}})
    except Exception as e:
        out.append({{"text": "", "error": repr(e)}})
print("###JSON###" + json.dumps(out))
'''
    r = subprocess.run([PY, "-c", snippet], capture_output=True, text=True, timeout=900)
    line = [l for l in r.stdout.splitlines() if l.startswith("###JSON###")]
    if not line:
        return [{"text": "", "error": (r.stderr or "")[-300:]} for _ in paths]
    return json.loads(line[0].replace("###JSON###", "", 1))


def hits(words, hyps):
    n, rows = 0, []
    for w, h in zip(words, hyps):
        txt = (h.get("text") or "").lower().strip().strip('.!?,')
        ok = txt == w or (w in txt.split())
        n += ok
        rows.append((w, h.get("text"), ok))
    return n, rows


CONFIGS = [
    ("base, beam5 (current)",
     {"beam_size": 5}),
    ("base, prompt + no-cond + t=0",
     {"beam_size": 5, "initial_prompt": PROMPT, "condition_on_previous_text": False,
      "temperature": 0.0, "no_speech_threshold": 0.9, "log_prob_threshold": None,
      "compression_ratio_threshold": None}),
    ("base, greedy + prompt",
     {"beam_size": 1, "initial_prompt": PROMPT, "condition_on_previous_text": False,
      "temperature": 0.0, "no_speech_threshold": 0.95}),
]

def main():
    nat = [os.path.join(NAT_DIR, f"nat_{w}.wav") for w in WORDS]
    cs = [os.path.join(CS_DIR, f"cs_{w}.wav") for w in WORDS]
    missing = [p for p in nat + cs if not os.path.exists(p)]
    if missing:
        print("MISSING:", missing)
    print(f"model glob: {BASE_GLOB}")
    for name, kw in CONFIGS:
        print(f"\n=== {name} ===")
        nh = run(BASE_GLOB, kw, nat)
        ch = run(BASE_GLOB, kw, cs)
        nhits, nrows = hits(WORDS, nh)
        chits, crows = hits(WORDS, ch)
        print(f"{'word':6s} {'natural heard':22s} {'cs heard':22s}")
        for (w, nh_txt, ok1), (_, ch_txt, ok2) in zip(nrows, crows):
            print(f"{w:6s} {str(nh_txt)!r:22s} {str(ch_txt)!r:22s} {'NAT-OK' if ok1 else '':7s} {'CS-OK' if ok2 else ''}")
        print(f"NATURAL oracle control: {nhits}/8   COPY-SYNTH: {chits}/8")


if __name__ == "__main__":
    main()
