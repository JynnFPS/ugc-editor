"""ugc batch <Campaign> [clip names ...] [--jobs 2]: edit many raw clips at once.

Makes a project for every raw clip that has none yet (or only the clips named), then runs `ugc all` on them
side by side (default 2 at a time: transcription is the heavy part). Each one's output goes to
<project>/work/all.log; a summary at the end says which finished and which failed (with the log's last lines).
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import config
from .organize import client_dir

LAUNCHER = os.path.join(config.EDITOR, "bin", "ugc")


def run_one(proj):
    os.makedirs(os.path.join(proj, "work"), exist_ok=True)
    log = os.path.join(proj, "work", "all.log")
    t = time.time()
    with open(log, "w") as f:
        r = subprocess.run([LAUNCHER, "all", proj], stdout=f, stderr=subprocess.STDOUT)
    return proj, r.returncode, time.time() - t, log


def main(args):
    if not args or args[0].startswith("-"):
        print(__doc__); return
    camp = client_dir(args[0])
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else 2
    names = [a for i, a in enumerate(args[1:], 1) if not a.startswith("--") and args[i - 1] != "--jobs"]
    raw = os.path.join(camp, "raw")
    clips = sorted(f for f in os.listdir(raw) if f.lower().endswith((".mov", ".mp4", ".m4v")) and not f.startswith("."))
    if names:
        clips = [c for c in clips if any(n in c for n in names)]
    projs = []
    for c in clips:
        p = os.path.join(camp, "edits", os.path.splitext(c)[0])
        done = os.path.isdir(os.path.join(p, "out")) and any(f.endswith(".mp4") for f in os.listdir(os.path.join(p, "out")))
        if done and not names:
            continue
        if not os.path.isdir(p):
            subprocess.run([LAUNCHER, "new", os.path.join(raw, c)], check=True, stdout=subprocess.DEVNULL)
        projs.append(p)
    if not projs:
        print("nothing new to edit (every raw clip already has an export; name clips to redo them)"); return
    print(f"editing {len(projs)} clips, {jobs} at a time: " + ", ".join(os.path.basename(p) for p in projs))
    with ThreadPoolExecutor(jobs) as ex:
        res = list(ex.map(run_one, projs))
    bad = 0
    for p, rc, dt, log in res:
        ok = rc == 0
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(p)}  ({dt / 60:.1f} min)  log: {log}")
        if not ok:
            print("       " + "\n       ".join(open(log).read().strip().splitlines()[-4:]))
    print(f"{len(res) - bad} of {len(res)} done. Each one still needs the QA read in SKILL.md (edit.txt retakes, the sheets).")
    if bad:
        sys.exit(1)
