"""Stage 4a: caption plan + images, checked against the red zone.

Rules ([captions] in rules.toml):
- 2-3 words on screen at a time (min_words / max_words); a caption never runs across punctuation or a long pause.
- One size for every caption. Too wide -> re-split the words, never shrink.
- Fixed position (center_x, center_y) for the whole video, hook included. Never moves.
- Width limit depends on height: below y 958 (the right button column) max_width_low, else max_width_high.
- Every caption image is checked against the red zone; the render fails if one touches it.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import SafeZone, path

BUTTON_COLUMN_Y = 958


class Style:
    def __init__(self, C):
        self.C = C
        self.font = ImageFont.truetype(path(C["font"]), C["size"])
        try:                                                  # variable font: optical size, width, weight, slant
            axes = {a["name"]: a for a in self.font.get_variation_axes()}
            vals = [{b"Weight": C.get("weight", 700), b"Width": 100, b"Optical size": 36}.get(n, a["default"])
                    for n, a in axes.items()]
            self.font.set_variation_by_axes(vals)
        except OSError:                                       # not a variable font
            pass
        self.pad = C["stroke"] + 14
        self._fit = {}

    def text(self, words):
        t = " ".join(words)
        return {"lower": t.lower(), "upper": t.upper()}.get(self.C["case"], t)

    def width(self, words):
        return self.font.getlength(self.text(words)) + 2 * self.C["stroke"]

    def image(self, text):
        C, f, pad = self.C, self.font, self.pad
        l, t, r, b = f.getbbox(text, stroke_width=C["stroke"])
        im = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
        xy = (pad - l, pad - t)
        if C["shadow"]:
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).text((xy[0] + 2, xy[1] + 4), text, font=f, fill=(0, 0, 0, 150),
                                    stroke_width=C["stroke"], stroke_fill=(0, 0, 0, 150))
            im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(5)))
        ImageDraw.Draw(im).text(xy, text, font=f, fill=tuple(C["fill"]) + (255,),
                                stroke_width=C["stroke"], stroke_fill=tuple(C["stroke_fill"]) + (255,))
        return im

    def place(self, im):
        """Top-left so the drawn text (not the padding) is centred on (center_x, center_y)."""
        a = np.asarray(im)[:, :, 3] > 0
        ys, xs = np.nonzero(a)
        cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        return round(self.C["center_x"] - cx), round(self.C["center_y"] - cy)

    def fits(self, words, zone):
        """Text within the width limit AND the fully drawn caption (stroke + shadow) clear of the red zone."""
        if self.width(words) > self.max_width():
            return False
        key = tuple(words)
        if key not in self._fit:
            im = self.image(self.text(words)); x, y = self.place(im)
            self._fit[key] = zone.hits(np.asarray(im)[:, :, 3], x, y) == 0
        return self._fit[key]

    def max_width(self):
        half = self.C["size"] * 0.75
        low = self.C["center_y"] + half > BUTTON_COLUMN_Y
        return self.C["max_width_low"] if low else self.C["max_width_high"]


def _chunk(phrase, fits, lo, hi):
    """Split one phrase into captions of lo..hi words (singles only when unavoidable), every chunk fitting.
    Fewest singles, then fewest captions, then bigger captions first (5 -> 3+2, 4 -> 2+2)."""
    n = len(phrase)
    best = [None] * (n + 1); best[n] = (0, 0, ())
    for i in range(n - 1, -1, -1):
        for size in range(min(hi, n - i), 0, -1):
            if size < lo and n - i > size and best[i + size] is not None and any(
                    best[i + k] is not None and fits(phrase[i:i + k]) for k in range(lo, min(hi, n - i) + 1)):
                continue                                      # a single only if no 2-3 chunk works here
            if not fits(phrase[i:i + size]) and size > 1:
                continue
            if best[i + size] is None:
                continue
            s1, c1, sz = best[i + size]
            cand = (s1 + (size < lo), c1 + 1, (-size,) + sz)
            if best[i] is None or cand < best[i]:
                best[i] = cand
    out, i = [], 0
    for size in (-x for x in best[0][2]):
        out.append(phrase[i:i + size]); i += size
    return out


def group(words, st, C, zone):
    """words: [{w, s, e}] on the output timeline -> list of word lists.
    Hard breaks: . ? ! : ; and pauses > break_on_pause. Commas break too, but a lone word between commas joins
    a neighbour when the result is still <= max_words. Each phrase is then split evenly into 2-3 word captions."""
    lo, hi = C["min_words"], C["max_words"]
    fits = lambda g: st.fits([x["w"] for x in g], zone)
    hard = ".?!:;" if C["break_on_punctuation"] else ""
    soft = "," if C["break_on_punctuation"] else ""
    phrases, cur, kinds = [], [], []
    for k, w in enumerate(words):
        cur.append(w)
        gap = words[k + 1]["s"] - w["e"] if k + 1 < len(words) else 9
        end = w["w"][-1:]
        if (hard and end in hard) or gap > C["break_on_pause"]:
            phrases.append(cur); kinds.append("hard"); cur = []
        elif soft and end in soft:
            phrases.append(cur); kinds.append("soft"); cur = []
    if cur:
        phrases.append(cur); kinds.append("hard")
    merged, mk = [], []                                       # lone comma-words join a neighbour
    for ph, kd in zip(phrases, kinds):
        if merged and mk[-1] == "soft" and (len(ph) < lo or len(merged[-1]) < lo) \
                and len(merged[-1]) + len(ph) <= hi and fits(merged[-1] + ph):
            merged[-1] = merged[-1] + ph; mk[-1] = kd
        else:
            merged.append(ph); mk.append(kd)
    return [g for ph in merged for g in _chunk(ph, fits, lo, hi)]


def plan(proj, cfg, report=False):
    work = os.path.join(proj, "work")
    C, FPS = cfg["captions"], cfg["video"]["fps"]
    clips = json.load(open(os.path.join(work, "clips.json")))
    total = clips["total"]
    words = [w for c in clips["clips"] for w in c["out_words"]]
    st = Style(C)
    zone = SafeZone.from_cfg(cfg)
    groups = group(words, st, C, zone)
    snap = lambda t: round(round(t * FPS) / FPS, 4)
    caps = []
    os.makedirs(os.path.join(work, "caps"), exist_ok=True)
    for k, g in enumerate(groups):
        s, e = g[0]["s"], g[-1]["e"]
        nxt = groups[k + 1][0]["s"] if k + 1 < len(groups) else total
        end = nxt if nxt - e <= C["hold_max"] else min(total, e + 0.2)
        text = st.text([x["w"] for x in g])
        im = st.image(text); x, y = st.place(im)
        zone.check(np.asarray(im)[:, :, 3], x, y, f'caption "{text}"')
        path = os.path.join(work, "caps", f"{k:03d}.png"); im.save(path)
        caps.append({"s": snap(max(0.0, s if k else 0.0)), "e": snap(end), "text": text, "png": path, "x": x, "y": y,
                     "w": im.size[0], "h": im.size[1]})
    for a, b in zip(caps, caps[1:]):                          # never two on screen at once
        a["e"] = min(a["e"], b["s"])
    json.dump(caps, open(os.path.join(work, "captions.json"), "w"), indent=1)
    if report:
        n = [len(c["text"].split()) for c in caps]
        print(f"captions: {len(caps)} captions, words per caption {dict(sorted({k: n.count(k) for k in set(n)}.items()))}, "
              f"widest {max(c['w'] for c in caps)} px image, all clear of the red zone")
        singles = [c["text"] for c in caps if len(c["text"].split()) < C["min_words"]]
        if singles:
            print(f"   single-word captions (nothing to pair with across punctuation/pause): {singles}")
    return caps
