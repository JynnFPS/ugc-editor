"""Client folders and clip sorting.

Every client gets the same layout (`ugc client <Name>` makes it):

  <Client>/
    inbox/          drop new uploads here (MP4/MOV, any names)
    raw/            talking clips, named by what's said:   2026-11-24_how-i-quit-my-9-5.mov
    broll/          clips with no talking:                 2026-10-25_screen-recording_8s.mp4
    assets/         logos, app demos, screenshots, images from the inbox
    references/     reference reels (ugc ref <url> --client <Name>)
    edits/          one ugc project per video (ugc new <Client>/raw/<clip>)
    finished/       exports, by date: finished/2026-12-05/<name>.mp4

`ugc sort <Client>` names and files everything in <Client>/inbox:
  - date: when it was filmed (the file's own creation time, local), else the file date
  - name: the first thing said (filler like "so", "okay", "hi guys" dropped), up to 7 words
  - same hook twice (retakes) -> -2, -3 ...; an exact duplicate of a clip already filed is skipped
  - nothing said -> broll/, called screen-recording (phone-screen shape) or broll, plus its length
Every move is logged; `ugc sort <Client> --undo` puts the last batch back exactly as it was.
`ugc sort <any folder>` (no inbox inside) renames clips in place instead.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata

from . import config, media

ROOT = config.root()
LAYOUT = ["inbox", "raw", "broll", "assets", "references", "edits", "finished"]
VIDEO = (".mp4", ".mov", ".m4v")
IMAGE = (".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif")
FILLER = {"so", "okay", "ok", "um", "uh", "umm", "uhh", "alright", "all", "right", "well", "like", "hey", "hi",
          "hello", "guys", "yeah", "yo", "and", "but"}
MAX_WORDS = 7


def client_dir(name_or_path):
    p = os.path.expanduser(name_or_path)
    return os.path.abspath(p if os.path.isabs(p) or os.path.exists(p) else os.path.join(ROOT, p))


def make_client(name_or_path):
    d = client_dir(name_or_path)
    for sub in LAYOUT:
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    print(f"client folder {d}\n  " + "  ".join(s + "/" for s in LAYOUT))
    return d


def filmed(path):
    tags = media.probe_tags(path)
    for k in ("com.apple.quicktime.creationdate", "creation_time"):
        if tags.get(k):
            try:
                t = dt.datetime.fromisoformat(tags[k].replace("Z", "+00:00"))
                return (t.astimezone() if t.tzinfo else t).date()
            except ValueError:
                pass
    return dt.date.fromtimestamp(os.path.getmtime(path))


def fingerprint(path):
    h = hashlib.sha1(); size = os.path.getsize(path); h.update(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(1 << 20)); f.seek(max(0, size - (1 << 20))); h.update(f.read(1 << 20))
    return h.hexdigest()


def slug(text):
    """First sentence with real words (skipping "hi guys!", "okay so"), filler dropped, up to MAX_WORDS words."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)               # 20,000 -> 20000
    for sentence in re.split(r"(?<=[.?!])\s+", text.strip()):
        words = re.sub(r"[^\w\s%'-]", " ", sentence.lower()).replace("'", "").split()
        while words and words[0] in FILLER:
            words.pop(0)
        if len(words) >= 2:
            return "-".join(words[:MAX_WORDS])[:60].strip("-")
    return ""


def hooks(paths, cfg):
    """First ~40 s of each clip -> its text, with one WhisperX model loaded for the whole batch."""
    import whisperx
    W = cfg["words"]; out = {}
    model = None
    for dev in dict.fromkeys([W.get("whisper_device", "cpu"), "cpu"]):
        try:
            model = whisperx.load_model("small", dev, compute_type=W["compute_type"], language=W["language"]); break
        except Exception:
            if dev == "cpu":
                raise
    for p in paths:
        if not media.has_audio(p):
            out[p] = ""; continue
        x = media.pcm(p, t=40.0)
        segs = model.transcribe(x, batch_size=8, language=W["language"])["segments"] if len(x) > 8000 else []
        out[p] = " ".join(s["text"].strip() for s in segs)
    return out


def green_share(path):
    """Share of chroma-green pixels across 3 frames (green-screen footage)."""
    import numpy as np
    d = float(media.probe(path)["format"]["duration"]); shares = []
    for t in (d * 0.2, d * 0.5, d * 0.8):
        raw = media.run([media.FF, "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=64:114",
                         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], text=False).stdout
        if len(raw) == 64 * 114 * 3:
            a = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(int)
            shares.append(((a[:, 1] > a[:, 0] + 40) & (a[:, 1] > a[:, 2] + 25)).mean())
    return max(shares) if shares else 0.0


def _unique(folder, stem, ext, taken):
    name, k = f"{stem}{ext}", 2
    while os.path.exists(os.path.join(folder, name)) or os.path.join(folder, name) in taken:
        name = f"{stem}-{k}{ext}"; k += 1
    return os.path.join(folder, name)


def sort(target, cfg, dry=False):
    d = client_dir(target)
    is_client = os.path.isdir(os.path.join(d, "inbox"))
    src = os.path.join(d, "inbox") if is_client else d
    files = sorted(os.path.join(src, f) for f in os.listdir(src)
                   if not f.startswith(".") and f.lower().endswith(VIDEO + IMAGE))
    if not files:
        print(f"nothing to sort in {src}"); return
    meta = os.path.join(d, ".ugc"); os.makedirs(meta, exist_ok=True)
    index_p = os.path.join(meta, "index.json")
    index = json.load(open(index_p)) if os.path.exists(index_p) else {}

    vids = [f for f in files if f.lower().endswith(VIDEO)]
    print(f"sorting {len(vids)} clips" + (f" + {len(files) - len(vids)} images" if len(files) > len(vids) else "")
          + f" in {src}")
    texts = hooks(vids, cfg) if vids else {}
    plan, taken, batch_fp = [], set(), {}
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        fp = fingerprint(f)
        if fp in batch_fp:
            plan.append((f, None, f"duplicate of {os.path.basename(batch_fp[fp])} (same batch), left in inbox")); continue
        if fp in index and os.path.exists(index[fp]) and os.path.abspath(index[fp]) != f:
            plan.append((f, None, f"duplicate of {os.path.relpath(index[fp], d)}, left in inbox")); continue
        batch_fp[fp] = f
        day = filmed(f).isoformat()
        if ext in IMAGE:
            folder = os.path.join(d, "assets") if is_client else src
            stem = f"{day}_{re.sub(r'[^a-z0-9]+', '-', os.path.splitext(os.path.basename(f))[0].lower()).strip('-')}"
            new = _unique(folder, stem, ext, taken); kind = "image"
        else:
            text = texts.get(f, "")
            s = slug(text)
            if len(s.split("-")) >= 2:
                folder = os.path.join(d, "raw") if is_client else src
                kind = "talking"
            else:
                info = media.probe(f)
                v = next((x for x in info["streams"] if x["codec_type"] == "video"), {})
                ratio = v.get("width", 9) / max(1, v.get("height", 16))
                look = ("screen-recording" if ratio < 0.52 or ratio > 2
                        else "greenscreen" if green_share(f) > 0.2 else "broll")
                s = f"{look}_{round(float(info['format']['duration']))}s"
                folder = os.path.join(d, "broll") if is_client else src
                kind = "no talking" + (" (has sound, but no speech)" if media.has_audio(f) and look != "screen-recording" else "")
            new = _unique(folder, f"{day}_{s}", ext, taken)
        if os.path.abspath(new) == os.path.abspath(f):
            continue
        taken.add(new); plan.append((f, new, kind)); index[fp] = new

    w = max(len(os.path.basename(a)) for a, _, _ in plan) if plan else 0
    for a, b, kind in plan:
        print(f"  {os.path.basename(a):<{w}}  ->  " + (os.path.relpath(b, d) if b else f"(skipped: {kind})")
              + (f"   [{kind}]" if b and kind != "talking" else ""))
    if dry:
        print("dry run: nothing moved"); return
    batch = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "moves": []}
    for a, b, _ in plan:
        if b:
            os.makedirs(os.path.dirname(b), exist_ok=True); shutil.move(a, b)
            batch["moves"].append([a, b])
    if batch["moves"]:
        with open(os.path.join(meta, "sort_log.jsonl"), "a") as f:
            f.write(json.dumps(batch) + "\n")
        json.dump(index, open(index_p, "w"), indent=0)
    print(f"moved {len(batch['moves'])} files (undo: ugc sort {target} --undo)")


def undo(target):
    d = client_dir(target)
    log = os.path.join(d, ".ugc", "sort_log.jsonl")
    if not os.path.exists(log):
        print("nothing to undo"); return
    lines = open(log).read().splitlines()
    batch = json.loads(lines[-1]); n = 0
    for a, b in reversed(batch["moves"]):
        if os.path.exists(b) and not os.path.exists(a):
            os.makedirs(os.path.dirname(a), exist_ok=True); shutil.move(b, a); n += 1
        else:
            print(f"  left alone (moved or replaced since): {b}")
    open(log, "w").write("\n".join(lines[:-1]) + ("\n" if lines[:-1] else ""))
    print(f"undid {n} moves from {batch['time']}")
