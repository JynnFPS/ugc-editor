"""ugc deliver <Campaign> [--day YYYY-MM-DD] [--approved] [--done FILE ...]

Lists a campaign's finished edits for the day (default today) as JSON, ready for upload: path, size, sha256
(the Drive connector uploads from a "sha256:<hash>:<path>" reference, so the video never passes through the chat),
the review verdict if any, and whether it was delivered already. --approved keeps only edits approved in /review.
--done FILE ... records files as delivered (in finished/<day>/delivered.json) after the upload.
The campaign's Drive folder is [deliver] drive_folder in its client.toml (a folder link or id).
"""
import datetime as dt
import hashlib
import json
import os
import tomllib

from . import config
from .organize import client_dir


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(args):
    if not args or args[0].startswith("-"):
        print(__doc__); return
    camp = client_dir(args[0])
    day = args[args.index("--day") + 1] if "--day" in args else dt.date.today().isoformat()
    dirs = [d for d in (os.path.join(camp, "finished", day), os.path.join(camp, "finished videos", day)) if os.path.isdir(d)]
    if "--done" in args:
        for f in args[args.index("--done") + 1:]:
            d = next((d for d in dirs if os.path.exists(os.path.join(d, os.path.basename(f)))), None)
            if not d:
                raise SystemExit(f"not in finished/{day}: {f}")
            p = os.path.join(d, "delivered.json"); r = json.load(open(p)) if os.path.exists(p) else {}
            r[os.path.basename(f)] = dt.datetime.now().isoformat(timespec="seconds")
            json.dump(r, open(p, "w"), indent=1)
        print("recorded"); return
    ct = os.path.join(camp, "client.toml")
    folder = tomllib.load(open(ct, "rb")).get("deliver", {}).get("drive_folder") if os.path.exists(ct) else None
    out = []
    for d in dirs:
        rev = json.load(open(os.path.join(d, "review.json"))) if os.path.exists(os.path.join(d, "review.json")) else {}
        dl = json.load(open(os.path.join(d, "delivered.json"))) if os.path.exists(os.path.join(d, "delivered.json")) else {}
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith((".mp4", ".mov")) or f.startswith("."):
                continue
            st = rev.get(f, {}).get("status")
            if "--approved" in args and st != "approved":
                continue
            p = os.path.join(d, f)
            out.append({"file": f, "path": p, "mb": round(os.path.getsize(p) / 1e6, 1), "sha256": _sha(p),
                        "mime": "video/mp4" if f.lower().endswith(".mp4") else "video/quicktime",
                        "review": st, "delivered": dl.get(f)})
    print(json.dumps({"campaign": os.path.basename(camp), "day": day, "drive_folder": folder, "files": out}, indent=1))
