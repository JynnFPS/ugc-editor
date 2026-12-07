"""Stage 5: checks on the export -> out/qa/<name>_verify.txt + <name>_sheet.jpg

1. Red-zone sheet: one frame per clip (on a caption), red zone tinted, cyan centre line.
2. Words: re-transcribe the export and diff against the kept words (a clipped or lost word shows up here).
3. Sync: cross-correlate each clip's audio in cut.mov against the source; any lag > 1 frame fails.
4. Pauses: 10 ms RMS scan of the cut for pauses >= max_pause (not silencedetect: noise spikes hide pauses).
5. Loudness and true peak of the export.
"""
import difflib
import json
import os
import re

import numpy as np
from PIL import Image, ImageDraw

from . import media
from .config import SafeZone
from .words import norm


def _frame(path, t, W, H):
    raw = media.run([media.FF, "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-f", "rawvideo",
                     "-pix_fmt", "rgb24", "-"], text=False).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)


def sheet(out, clips, caps, cfg, path):
    W, H = cfg["video"]["width"], cfg["video"]["height"]
    zone = SafeZone.from_cfg(cfg)
    times = []
    for c in clips:
        a, b = c["pieces"][0]["out"], c["pieces"][-1]["out"] + c["pieces"][-1]["frames"] / cfg["video"]["fps"]
        on = [k for k in caps if k["s"] < b and k["e"] > a]
        times.append(max(a, on[0]["s"]) + 0.05 if on else (a + b) / 2)
    tiles = []
    for t in times:
        im = Image.fromarray(zone.tint(_frame(out, t, W, H)))
        ImageDraw.Draw(im).line([(W // 2, 0), (W // 2, H)], fill=(0, 255, 255), width=3)
        tiles.append(im.resize((270, 480)))
    cols = 8; rows = (len(tiles) + cols - 1) // cols
    sh = Image.new("RGB", (cols * 270, rows * 480))
    for i, t in enumerate(tiles):
        sh.paste(t, ((i % cols) * 270, (i // cols) * 480))
    sh.save(path, quality=85)


def sync(work, clips, fps):
    src = media.pcm(os.path.join(work, "src30.mov")); cut = media.pcm(os.path.join(work, "cut.mov"))
    SR, R = media.SR, int(0.1 * media.SR)
    bad, lags = [], []
    for i, c in enumerate(clips):
        for p in c["pieces"]:
            if p["speed"] != 1.0 or p["frames"] < 0.3 * fps:
                continue
            o, n = int(p["out"] * SR), int(p["frames"] / fps * SR)
            s = int(p["src"][0] * SR)
            x = cut[o + R:o + n - R]
            if len(x) < SR * 0.1:
                continue
            seg = src[s:s + n]
            best = max(range(-R // 16, R // 16 + 1),               # 1 ms steps within +-100 ms
                       key=lambda L: float(np.dot(x, seg[R + 16 * L:R + 16 * L + len(x)]))
                       if 0 <= R + 16 * L and R + 16 * L + len(x) <= len(seg) else -1e9)
            lag = best * 16 / SR; lags.append(lag)
            if abs(lag) > 1 / fps:
                bad.append((i, round(lag, 3)))
    return lags, bad


def pauses(work, cfg):
    C = cfg["cuts"]
    db = media.median_smooth(media.loudness(media.pcm(os.path.join(work, "cut.mov"))), C["smooth_frames"])
    q = db < C["pause_db"]; out = []; i = 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            if (j - i) * media.HOP >= C["max_pause"]:
                out.append((round(i * media.HOP, 2), round((j - i) * media.HOP, 2)))
            i = j
        else:
            i += 1
    return out


def words_check(out, clips, cfg, fast):
    import whisperx
    from .words import transcribe
    segs = transcribe(whisperx.load_audio(out), cfg, "small" if fast else "medium")
    got = [norm(t) for s in segs for t in s["text"].replace("-", " ").split() if norm(t)]
    want = [norm(t) for c in clips for w in c["out_words"] for t in w["w"].replace("-", " ").split() if norm(t)]
    sm = difflib.SequenceMatcher(None, want, got, autojunk=False)
    diffs = [f"{op}: '{' '.join(want[max(0, i1 - 2):i2 + 2])}' -> '{' '.join(got[max(0, j1 - 2):j2 + 2])}'"
             for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
    return round(sm.ratio(), 3), diffs


def verify(proj, cfg, fast=False):
    work = os.path.join(proj, "work")
    out = json.load(open(os.path.join(work, "render.json")))["out"]
    clips = json.load(open(os.path.join(work, "clips.json")))["clips"]
    caps = json.load(open(os.path.join(work, "captions.json")))
    name = os.path.splitext(os.path.basename(out))[0]
    qa = os.path.join(proj, "out", "qa"); os.makedirs(qa, exist_ok=True)
    fps = cfg["video"]["fps"]

    sheet(out, clips, caps, cfg, os.path.join(qa, f"{name}_sheet.jpg"))
    lags, bad = sync(work, clips, fps)
    ps = pauses(work, cfg)
    eb = media.run([media.FF, "-nostats", "-i", out, "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)[-1]; pk = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", eb)[-1]
    ratio, diffs = words_check(out, clips, cfg, fast)

    rep = [f"{os.path.basename(out)}",
           f"  length {media.duration(out):.2f}s, {len(clips)} clips, {len(caps)} captions",
           f"  loudness {I} LUFS, true peak {pk} dBFS",
           f"  sync: {len(lags)} clips checked, worst lag {max(map(abs, lags)) * 1000 if lags else 0:.0f} ms"
           + (f"  FAIL {bad}" if bad else "  ok"),
           f"  pauses >= {cfg['cuts']['max_pause']}s left: {len(ps)}" + (f"  {ps[:10]}" if ps else ""),
           f"  words: match {ratio}, {len(diffs)} differences (whisper rewording is noise; a missing word is not)"]
    rep += ["    " + d for d in diffs]
    rep.append(f"  red-zone sheet: {os.path.join(qa, name + '_sheet.jpg')}")
    txt = "\n".join(rep); open(os.path.join(qa, f"{name}_verify.txt"), "w").write(txt + "\n"); print(txt)
    if bad:
        raise SystemExit("VERIFY FAIL: audio/video sync")
