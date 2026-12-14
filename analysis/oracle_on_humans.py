#!/usr/bin/env python3
"""Ask the oracle about humans.

The hVd assay grades the synth against pocket-clone renders, and the synth fails 6/8 while
the clone fails 2/8. But the clone's vowels measure further from the human range than the
synth's do in several places (section comparing our renders to the 48 women) — i.e. the
"reference" bar may be hyper-articulated, which would make it easy for a recogniser and
unfair to anything closer to human norms.

So run the same oracle over the 48 real women saying the same eight words. If a recogniser
scores materially worse on human speech than on the clone, the assay rewards exaggeration
and the 6/8 figure is an artifact of the ruler, not a property of the synth.

Usage: oracle_on_humans.py [group] ; writes JSON + prints a table
"""
import csv
import json

import librosa
import soundfile as sf
import os
import sys
import time

from faster_whisper import WhisperModel

CSV = "/mnt/data/hillenbrand/vowdata.csv"
AUDIO = "/mnt/data/hillenbrand/audio"
WORDS = {"iy": "heed", "ih": "hid", "eh": "head", "ae": "had",
         "ah": "hod", "uh": "hud", "oo": "hood", "uw": "whod"}
EXPECT = {
    "heed": {"heed", "he'd", "he d", "hede"},
    "hid": {"hid", "hidd", "hid."},
    "head": {"head", "hed"},
    "had": {"had", "hadd"},
    "hod": {"hod", "hodd", "hodge"},
    "hud": {"hud", "hudd"},
    "hood": {"hood", "hudd", "who d"},
    "whod": {"who'd", "whod", "who d", "who d.", "who'd.", "hued"},
}


def norm(s):
    return s.strip().lower().strip(".?!,")


group = sys.argv[1] if len(sys.argv) > 1 else "women"
gid = {"women": "w", "men": "m"}[group]
rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
        if r["gid"] == gid and r["vid"] in WORDS]
print(f"oracle over {len(rows)} {group} files", flush=True)

model = WhisperModel("base", device="cpu", compute_type="int8")
res = {}
t0 = time.time()
for i, r in enumerate(rows, 1):
    p = os.path.join(AUDIO, f"{r['fid']}.wav")
    if not os.path.exists(p):
        continue
    word = WORDS[r["vid"]]
    try:
        y, sr = sf.read(p)
        if y.ndim > 1:
            y = y.mean(1)
        if sr != 16000:
            y = librosa.resample(y.astype("float32"), orig_sr=sr, target_sr=16000)
        segs, _ = model.transcribe(y.astype("float32"), language="en", beam_size=1, temperature=0.0)
        heard = norm(" ".join(s.text for s in segs))
    except Exception as e:  # noqa: BLE001
        heard = f"<error: {e}>"
    ok = heard in EXPECT[word]
    res.setdefault(word, []).append({"fid": r["fid"], "heard": heard, "ok": ok})
    print(f"[{i}/{len(rows)}] {r['fid']:<8} expect={word:<5} heard={heard!r:<20} {'OK' if ok else 'MISS'}", flush=True)

out = {"group": group, "model": "faster-whisper base int8", "results": res,
       "elapsed_s": round(time.time() - t0, 1)}
path = f"/home/adora/narusya-voice/data/oracle_human_{group}.json"
with open(path, "w") as fh:
    json.dump(out, fh, indent=1)

print(f"\n=== recogniser accuracy on REAL {group} speech (hVd frame) ===")
tot = ok = 0
for w, items in res.items():
    k = sum(1 for x in items if x["ok"])
    tot += len(items); ok += k
    conf = {}
    for x in items:
        if not x["ok"]:
            conf[x["heard"]] = conf.get(x["heard"], 0) + 1
    top = ", ".join(f"{h!r}x{c}" for h, c in sorted(conf.items(), key=lambda kv: -kv[1])[:3])
    print(f"{w:<6} {k:>3}/{len(items):<3} {100*k/max(1,len(items)):5.0f}%   {top}")
print(f"\nTOTAL  {ok}/{tot} = {100*ok/max(1,tot):.0f}%   ({out['elapsed_s']} s)")
print(f"wrote {path}")
