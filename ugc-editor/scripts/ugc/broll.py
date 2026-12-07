"""ugc broll <project>: what b-roll there is, next to what is said when, so cutaways can be matched to lines.

Lists the campaign's b-roll and asset videos with their descriptions (kept in <Campaign>/broll/index.json, so each
clip is described once), makes work/broll_sheet.jpg (3 frames per clip, numbered) for clips not described yet, and
prints the cut's sentences with their times. Claude then describes new clips in index.json and writes the picks
into project.toml as [[fx.cutaway]] (see fx.py), then renders.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config, media

VIDEO = (".mp4", ".mov", ".m4v")


def clips_of(camp):
    out = []
    for sub in ("broll", "assets"):
        d = os.path.join(camp, sub)
        for r, _, fs in os.walk(d):
            for f in sorted(fs):
                if f.lower().endswith(VIDEO) and not f.startswith("."):
                    out.append(os.path.relpath(os.path.join(r, f), camp))
    return out


def _frame(p, t, w=216, h=384):
    raw = media.run([media.FF, "-v", "error", "-ss", f"{t:.2f}", "-i", p, "-frames:v", "1", "-vf",
                     f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
                     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], text=False).stdout
    return Image.fromarray(np.frombuffer(raw, np.uint8).reshape(h, w, 3)) if len(raw) == w * h * 3 else Image.new("RGB", (w, h))


def main(proj, cfg):
    camp = os.path.dirname(os.path.dirname(proj))
    idx_p = os.path.join(camp, "broll", "index.json")
    idx = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    clips = clips_of(camp)
    new = [c for c in clips if c not in idx]
    print(f"b-roll in {os.path.basename(camp)}: {len(clips)} videos ({len(new)} not described yet)")
    for i, c in enumerate(clips):
        d = media.duration(os.path.join(camp, c))
        print(f"  [{i + 1}] {c}  {d:.1f}s  " + (f"= {idx[c]}" if c in idx else "(new: see the sheet)"))
    if new:
        f = ImageFont.truetype(config.path("assets/fonts/TikTokSans-Variable.ttf"), 26)
        rows = []
        for c in new:
            p = os.path.join(camp, c); d = media.duration(p)
            row = Image.new("RGB", (3 * 216 + 60, 384), "white")
            ImageDraw.Draw(row).text((10, 10), str(clips.index(c) + 1), fill="black", font=f)
            for k, t in enumerate((0.1 * d, 0.5 * d, 0.9 * d)):
                row.paste(_frame(p, t), (60 + k * 216, 0))
            rows.append(row)
        sh = Image.new("RGB", (rows[0].width, 384 * len(rows)), "white")
        for k, r in enumerate(rows):
            sh.paste(r, (0, 384 * k))
        sp = os.path.join(proj, "work", "broll_sheet.jpg"); os.makedirs(os.path.dirname(sp), exist_ok=True)
        sh.save(sp, quality=85)
        print(f"  sheet of the new ones: {sp}  (describe each in {idx_p} as \"<path>\": \"<what it shows>\")")
    cl = os.path.join(proj, "work", "clips.json")
    if os.path.exists(cl):
        words = [w for c in json.load(open(cl))["clips"] for w in c["out_words"]]
        print("\nwhat is said when (cut timeline):")
        cur = []
        for w in words:
            cur.append(w)
            if w["w"][-1:] in ".?!" or w is words[-1]:
                print(f"  {cur[0]['s']:6.2f}s  {' '.join(x['w'] for x in cur)}"); cur = []
    else:
        print("\n(run `ugc cut` first to see the lines with times)")
