"""Stage 4c: talking-head effects -> work/fx.mov (the picture under the captions). Runs only when [fx] asks for something.

  [fx]
  title = "3 apps I can't live without"   # hook title: ALL CAPS, top of the frame, from the first frame for ~3-5 s
  title_style = "white"                    # white | yellow (no outline either way; emoji are Apple's)
  title_until = 0                          # seconds; 0 = auto (the cut nearest 4 s, within 3-5 s)
  zoom = true                              # punch-ins on jump cuts, alternating in/out, at most one change per zoom_every s
  zoom_in = 1.22
  zoom_every = 2.0

  [fx.logo]                                # the brand logo pops in for a moment each time the brand is said
  src = "logo.png"                         # in the campaign's assets/ (or an absolute path)
  word = "acme"                            # spoken word that triggers it (prefix match); mentions <1 s apart merge
  dur = 2.2
  size = 250

  [[fx.card]]                              # a demo card (app recording or screenshot) over the talking head
  at = "on the app"                        # starts at these spoken words (n = 2 for the second time they're said)
  src = "demo.mov"                         # video or image, in assets/
  dur = 4.5                                # at most 5 s
  segs = [[0, 3, 1.0], [8, 10, 2.0]]       # video: parts of the recording [from, to, speed]
  circle = [x0, y0, x1, y1]                # image: a red circle around this area (source px), slow push-in toward it
  crop_top = 160                           # source rows to cut off the top (phone status bar)

  [[fx.cutaway]]                           # b-roll full screen (the voice keeps playing, captions stay)
  at = "every deal means"                  # starts at these spoken words
  src = "2026-11-24_broll_10s.mov"         # in the campaign's broll/ or assets/
  dur = 2.5                                # seconds on screen
  start = 1.0                              # where in the clip to start (s); speed = 1.0
                                           # back-to-back cutaways (< 0.6 s apart) are joined, and an end that falls
                                           # just before a jump cut runs on to the cut: the talking head never flashes

The speaker's face is tracked (Apple Vision, 4 frames a second). The render fails if the title covers the brows, a
zoom pushes the chin into the captions, a logo covers the face, or anything touches the red zone.
Ported from the per-campaign render2.py.
"""
import itertools
import json
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config
from . import text as T, media
from .config import SafeZone, SafeZoneError

TOOLS = os.path.join(config.EDITOR, "tools")
FACE_BIN = os.path.join(config.USER_DIR, "bin", "face")
TITLE_TOP, TITLE_W, CARD_TOP = 236, 940, 236
CUTAWAY_JOIN = 0.6   # seconds: a shorter gap between two cutaways is closed (no talking-head flash between them)
STYLES = {"yellow": (255, 222, 40, 255), "white": (255, 255, 255, 255)}


def active(cfg):
    F = cfg.get("fx", {})
    return bool(F.get("title") or F.get("zoom") or F.get("card") or F.get("logo") or F.get("cutaway"))


# ------------------------------------------------------------------ faces
def _face_bin():
    src = os.path.join(TOOLS, "face.swift")
    if not os.path.exists(FACE_BIN) or os.path.getmtime(FACE_BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(FACE_BIN), exist_ok=True)
        print("   compiling the face tracker (one time)...")
        subprocess.run(["swiftc", "-O", src, "-o", FACE_BIN], check=True, capture_output=True)
    return FACE_BIN


def track_faces(work, video, W, H):
    """[(t, [browTop, chin, x0, x1])] in output pixels, 4 samples a second. Cached in work/faces.json."""
    cache = os.path.join(work, "faces.json")
    key = f"{os.path.getsize(video)}-{os.path.getmtime(video)}"
    if os.path.exists(cache) and (c := json.load(open(cache))).get("key") == key:
        return [(t, v) for t, v in c["faces"]]
    d = os.path.join(work, "faceframes"); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    media.run([media.FF, "-v", "error", "-y", "-i", video, "-vf", f"fps=4,scale={W // 2}:{H // 2}", os.path.join(d, "%05d.png")])
    fl = sorted(os.listdir(d))
    out = subprocess.run([_face_bin()] + [os.path.join(d, f) for f in fl], capture_output=True, text=True).stdout
    faces = []
    for line in out.splitlines():
        p = line.split()
        if len(p) == 5:
            faces.append(((int(os.path.basename(p[0])[:5]) - 1) / 4 + 0.125, [int(v) * 2 for v in p[1:]]))
    for f in fl:
        os.remove(os.path.join(d, f))
    json.dump({"key": key, "faces": faces}, open(cache, "w"))
    return faces


# ------------------------------------------------------------------ title
def _font(size, weight=900):
    f = ImageFont.truetype(config.path("assets/fonts/TikTokSans-Variable.ttf"), size)
    try:
        axes = {a["name"]: a for a in f.get_variation_axes()}
        f.set_variation_by_axes([{b"Weight": min(weight, axes.get(b"Weight", {"maximum": weight})["maximum"]),
                                  b"Width": 100, b"Optical size": 36}.get(n, a["default"]) for n, a in axes.items()])
    except OSError:
        pass
    return f


def wrap(text, f, maxw):
    """fewest lines that fit, then the most even split"""
    ws = text.split()
    for n in range(1, len(ws) + 1):
        best = None
        for cuts in itertools.combinations(range(1, len(ws)), n - 1):
            lines = [" ".join(ws[a:b]) for a, b in zip((0,) + cuts, cuts + (len(ws),))]
            wmax = max(T.length(f, l) for l in lines)
            if wmax <= maxw and (best is None or wmax < best[0]):
                best = (wmax, lines)
        if best:
            return best[1]
    return ws


def _upper(text):
    return "".join(s if e else s.upper() for e, s in T.runs(text))


def title_layer(text, size, style, W, H):
    f = _font(size); pitch = round(size * 1.08)
    lines = wrap(_upper(text), f, TITLE_W)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    asc = f.getbbox("A")[1]
    for i, ln in enumerate(lines):
        x = W / 2 - T.length(f, ln) / 2; y = TITLE_TOP + i * pitch - asc + 6
        T.draw(sh, (x + 2, y + 4), ln, f, (0, 0, 0, 120), silhouette=True)
        T.draw(im, (x, y), ln, f, STYLES.get(style, STYLES["white"]))
    im = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)), im)
    ys = np.nonzero(np.asarray(im)[:, :, 3].max(1) > 0)[0]
    return im, int(ys.max()), lines


# ------------------------------------------------------------------ helpers
def _rounded(size, r):
    m = Image.new("L", size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), r, fill=255)
    return m


def _shadow(box, r, W, H, blur=18, alpha=110, dy=10):
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); x0, y0, x1, y1 = box
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + dy, x1, y1 + dy), r, fill=(0, 0, 0, alpha))
    return sh.filter(ImageFilter.GaussianBlur(blur))


def _asset(proj, p):
    p = os.path.expanduser(p)
    if os.path.isabs(p):
        return p
    camp = os.path.dirname(os.path.dirname(proj))
    for base in (os.path.join(camp, "assets"), os.path.join(camp, "broll"), os.path.join(camp, "raw"), proj):
        if os.path.exists(os.path.join(base, p)):
            return os.path.join(base, p)
    raise SystemExit(f"fx: can't find {p} in the campaign's assets/ or the project folder")


NUMS = {str(i): w for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                         "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _norm(w):
    """for matching spoken words: lower case, no punctuation, "1" = "one" """
    w = w.lower().strip(".,?!:;\"'")
    return NUMS.get(w, w)


# ------------------------------------------------------------------ build
def build(proj, cfg, base, caps, composed=False):
    if not active(cfg):
        return None
    F = cfg["fx"]; work = os.path.join(proj, "work")
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    zone = SafeZone.from_cfg(cfg)
    clips = json.load(open(os.path.join(work, "clips.json")))
    total = clips["total"]; NF = round(total * FPS)
    words = [w for c in clips["clips"] for w in c["out_words"]]
    starts = [c["pieces"][0]["out"] for c in clips["clips"]]
    cap_top = min(c["y"] for c in caps) if caps else round(H * 0.68)
    # scenes.toml: the [fx] title still goes on while the opening scenes are `full` (the talking head as filmed)
    full_until = 0.0
    if composed and os.path.exists(lj := os.path.join(work, "layout.json")):
        for sc in json.load(open(lj))["scenes"]:
            if not sc.get("full"):
                full_until = sc["t0"]; break
        else:
            full_until = total
    title_ok = F.get("title") and (not composed or full_until >= 2.0)
    faces = track_faces(work, base, W, H) if (not composed or title_ok) else []
    if composed and (F.get("zoom") or (F.get("title") and not title_ok)):
        print("   fx: scenes.toml already places the speaker; " + ("zoom is" if title_ok else "title and zoom are")
              + " skipped (cards and logo still apply)")
    log = []

    # --- title + its window
    title, MODE, TZ, TYO = None, "none", 1.0, 0.0
    TITLE_END = 0.0
    if title_ok:
        if F.get("title_until"):
            TITLE_END = float(F["title_until"])
        else:
            cands = [c for c in starts[1:] if 3.0 <= c <= 5.0] or [w["s"] for w in words if 3.0 <= w["s"] <= 5.0] or [min(4.0, total)]
            TITLE_END = min(cands, key=lambda c: abs(c - 4.0))
        if composed:
            TITLE_END = min(TITLE_END, full_until)
        hook = [v for t, v in faces if t < TITLE_END + 0.2]
        sizes = (88, 80, 74, 68, 62, 56)
        for mode in ("crop", "shrink"):                         # every size as a plain punch-in first, then shrink
            for size in sizes:
                title, title_bot, lines = title_layer(F["title"], size, F.get("title_style", "white"), W, H)
                if zone.hits(np.asarray(title)[:, :, 3]):
                    continue
                if not hook:
                    MODE = "plain"; break
                brow, chin = min(v[0] for v in hook), max(v[1] for v in hook)
                if mode == "crop":                              # top-anchored punch-in: brows under the title
                    TZ = max(1.0, (title_bot + 16) / max(1, brow))
                    if TZ <= 1.4 and chin * TZ <= cap_top - 14:
                        MODE = "crop"; break
                else:                                           # close-up: shrink the shot onto a blurred copy
                    TZ = min(1.0, (cap_top - 30 - title_bot - 16) / max(1, chin - brow))
                    if TZ >= 0.80:
                        MODE = "shrink"; TYO = title_bot + 16 - brow * TZ; break
            if MODE != "none":
                break
        if MODE == "none":
            raise SafeZoneError(f"TITLE FAIL: no title size fits between the red zone, the face and the captions")
        zone.check(np.asarray(title)[:, :, 3], 0, 0, "title")
        log.append(f'title {lines} @ {size}px until {TITLE_END:.2f}s ({ {"crop": f"punch-in {TZ:.2f}", "shrink": f"shrink {TZ:.2f}", "plain": "no face"}[MODE] })')

    # --- zoom plan (per clip, after the title)
    FACE = (int(np.median([(v[2] + v[3]) / 2 for _, v in faces])), int(np.median([(v[0] + v[1]) / 2 for _, v in faces]))) \
        if faces else (W // 2, H // 3)
    zplan, zin, last = [], False, -9.0
    ends = starts[1:] + [total]
    for a, b in zip(starts, ends):
        z = 1.0
        if F.get("zoom") and faces and not composed and a >= TITLE_END - 1e-6:
            if a - last >= F.get("zoom_every", 2.0):
                zin = not zin; last = a
            if zin:
                chins = [v[1] for t, v in faces if a - 0.15 <= t < b + 0.15]
                cmax = max(chins) if chins else FACE[1] + 300
                z = min(F.get("zoom_in", 1.22), (cap_top - 16 - FACE[1]) / max(1, cmax - FACE[1]))
                z = z if z >= 1.08 else 1.0
        zplan.append(z)
    if F.get("zoom"):
        log.append(f"zoom: {sum(z > 1 for z in zplan)} of {len(zplan)} clips punched in")

    def view(t):
        if t < TITLE_END and MODE == "shrink":
            return TZ, -(W / 2 - W / 2 * TZ) / TZ, -TYO / TZ
        if t < TITLE_END and MODE == "crop":
            return TZ, W / 2 - W / 2 / TZ, 0.0
        i = max([k for k, s in enumerate(starts) if s <= t + 1e-6] or [0]); z = zplan[i]
        return z, FACE[0] - FACE[0] / z, FACE[1] - FACE[1] / z

    def face_core(t, k=0.18):
        z, vx0, vy0 = view(t); out = []
        for tt, (brow, chin, fx0, fx1) in faces:
            if abs(tt - t) <= 0.13:
                w_ = fx1 - fx0
                out.append(((fx0 + k * w_ - vx0) * z, (brow - vy0) * z, (fx1 - k * w_ - vx0) * z, (chin - vy0) * z))
        return out

    # face vs title / captions
    for t, (brow, chin, *_) in faces:
        z, x0, y0 = view(t)
        if title is not None and MODE == "crop" and t < TITLE_END and (brow - y0) * z < title_bot + 8:
            raise SafeZoneError(f"FACE FAIL: title covers the brows at {t:.2f}s")
        if (chin - y0) * z > cap_top - 10 and z != 1.0:
            raise SafeZoneError(f"FACE FAIL: a zoom pushes the chin into the captions at {t:.2f}s")

    def phrase_t(ph, n=1):
        toks = [_norm(x) for x in ph.split()]; ws = [_norm(x["w"]) for x in words]
        hits = [k for k in range(len(ws)) if ws[k:k + len(toks)] == toks]
        if len(hits) < n:
            raise SystemExit(f'fx: the words "{ph}" are not in the cut')
        return words[hits[n - 1]]["s"]

    # --- logo pops
    logos, LG = [], F.get("logo") or {}
    if LG:
        for x in words:
            if _norm(x["w"]).startswith(_norm(LG["word"])) and x["s"] >= TITLE_END:
                if logos and x["s"] < logos[-1][1] + 1.0:
                    continue
                logos.append([max(0.0, x["s"] - 0.05), min(total, x["s"] - 0.05 + LG.get("dur", 2.2))])

    # --- cards
    cards, CARD_BOT = [], cap_top - 36
    od = os.path.join(work, "fxcards"); os.makedirs(od, exist_ok=True)
    for i, c in enumerate(F.get("card", [])):
        src_p = _asset(proj, c["src"])
        t0 = max(phrase_t(c["at"], c.get("n", 1)) - 0.05, TITLE_END)
        for a, b in logos:
            if a - 0.01 <= t0 < b:
                t0 = b
        f0 = round(t0 * FPS); f1 = min(NF, f0 + round(min(5.0, c.get("dur", 4.5)) * FPS))
        ct = c.get("crop_top", 160)
        if src_p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            src = Image.open(src_p).convert("RGB"); sw, sh_ = src.size
        else:
            pr = media.probe(src_p)["streams"]; v = next(s for s in pr if s.get("width"))
            sw, sh_, src = v["width"], v["height"], None
        ct = min(ct, sh_ // 4)
        ch = (CARD_BOT - CARD_TOP) // 2 * 2; cw = round(ch * sw / (sh_ - ct)) // 2 * 2
        if cw > 690:                                           # stay left of the button column below y 958
            cw = 690; ch = round(cw * (sh_ - ct) / sw) // 2 * 2
        x0 = W // 2 - cw // 2
        d = dict(name=os.path.basename(src_p), f0=f0, f1=f1, w=cw, h=ch, box=(x0, CARD_TOP, x0 + cw, CARD_TOP + ch),
                 mask=_rounded((cw, ch), 34), shadow=_shadow((x0, CARD_TOP, x0 + cw, CARD_TOP + ch), 34, W, H))
        if src is not None:
            src = src.crop((0, ct, sw, sh_))
            if c.get("circle"):
                cx0, cy0, cx1, cy1 = c["circle"]; cy0 -= ct; cy1 -= ct
                dr = ImageDraw.Draw(src)
                for k in range(3):
                    dr.ellipse((cx0 - k * 5, cy0 - k * 5, cx1 + k * 5, cy1 + k * 5), outline=(255, 45, 45), width=12)
                fc = ((cx0 + cx1) / 2, (cy0 + cy1) / 2)
            else:
                fc = (sw / 2, (sh_ - ct) / 2)
            d.update(img=src, fc=fc, zend=c.get("zoom", 1.18))
        else:
            segs = c.get("segs") or [[0, 99, 1.0]]
            g = "".join(f"[0:v]trim={a}:{b},setpts=(PTS-STARTPTS)/{sp}[s{k}];" for k, (a, b, sp) in enumerate(segs))
            g += "".join(f"[s{k}]" for k in range(len(segs))) + \
                f"concat=n={len(segs)}:v=1,fps={FPS},crop={sw}:{sh_ - ct}:0:{ct},scale={cw}:{ch}:flags=lanczos,format=rgb24"
            d["f"] = os.path.join(od, f"card{i}.mp4")
            media.run([media.FF, "-v", "error", "-y", "-i", src_p, "-an", "-filter_complex", g, "-frames:v", str(f1 - f0),
                       "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv444p", d["f"]])
        zone.check_box(d["box"], f"card {d['name']}")
        if any(d["f0"] < e["f1"] and e["f0"] < d["f1"] for e in cards):
            raise SafeZoneError(f"fx: card {d['name']} overlaps another card")
        cards.append(d); log.append(f"card {d['name']} {f0 / FPS:.2f}-{f1 / FPS:.2f}s")
    # --- cutaways: b-roll full screen
    cuts = []
    plan = []
    for c in F.get("cutaway", []):
        f0 = round(max(phrase_t(c["at"], c.get("n", 1)) - 0.05, TITLE_END) * FPS)
        plan.append([f0, min(NF, f0 + round(c.get("dur", 2.5) * FPS)), c])
    plan.sort(key=lambda p: p[0])
    # back-to-back cutaways meet exactly: a gap under CUTAWAY_JOIN s would flash the talking head for a few frames
    for a, b in zip(plan, plan[1:]):
        if 0 < b[0] - a[1] < CUTAWAY_JOIN * FPS:
            a[1] = b[0]
    # nor may one end a few frames before a jump cut: run it on to the cut so the old shot never flashes
    cut_frames = sorted(round(s * FPS) for s in starts)
    for k, p in enumerate(plan):
        nxt = plan[k + 1][0] if k + 1 < len(plan) else NF
        for cf in cut_frames:
            if p[1] < cf <= min(p[1] + round(0.25 * FPS), nxt):
                p[1] = cf
                break
    for i, (f0, f1, c) in enumerate(plan):
        src_p = _asset(proj, c["src"])
        p_ = os.path.join(od, f"cutaway{i}.mp4")
        sp = c.get("speed", 1.0)
        media.run([media.FF, "-v", "error", "-y", "-ss", str(c.get("start", 0)), "-i", src_p, "-an", "-vf",
                   f"setpts=PTS/{sp},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=rgb24",
                   "-frames:v", str(f1 - f0), "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv444p", p_])
        if any(f0 < e["f1"] and e["f0"] < f1 for e in cuts):
            raise SystemExit(f"fx: cutaway {c['src']} overlaps another cutaway")
        cuts.append(dict(name=os.path.basename(src_p), f0=f0, f1=f1, w=W, h=H, f=p_))
        log.append(f"cutaway {os.path.basename(src_p)} {f0 / FPS:.2f}-{f1 / FPS:.2f}s")
    logos = [l for l in logos if not any(c["f0"] / FPS - 0.01 <= l[0] < c["f1"] / FPS for c in cards)]
    for l in logos:
        for c in cards:
            if l[0] < c["f0"] / FPS < l[1]:
                l[1] = c["f0"] / FPS
    if logos:
        LS, LSC = LG.get("size", 250), LG.get("corner_size", 210)
        lg = Image.open(_asset(proj, LG["src"])).convert("RGBA").resize((LS, LS), Image.LANCZOS)
        LOGO = Image.new("RGBA", (LS, LS), (0, 0, 0, 0)); LOGO.paste(lg, (0, 0), _rounded((LS, LS), round(LS * 0.22)))

        def clear(box, a, b):
            x0, y0, x1, y1 = box; k = 0.18 if x0 < W / 2 < x1 else 0.25
            return all(not (x1 > fx0 and x0 < fx1 and y1 > fy0 and y0 < fy1)
                       for t, _ in faces if a - 0.2 <= t < b + 0.2 for fx0, fy0, fx1, fy1 in face_core(t, k))
        for l in logos:                          # under the chin, else above the brows, else a top corner
            cands = []
            zs = [fc for t, _ in faces if l[0] - 0.2 <= t < l[1] + 0.2 for fc in face_core(t)]
            if zs:
                b2, c2 = min(z[1] for z in zs), max(z[3] for z in zs)
                below = round(max(c2 + 40, (c2 + cap_top - LS) / 2)); cands.append((W // 2 - LS // 2, below, W // 2 + LS // 2, below + LS))
                above = round(b2 - 30 - LS); cands.append((W // 2 - LS // 2, above, W // 2 + LS // 2, above + LS))
            cands += [(1000 - LSC, 250, 1000, 250 + LSC), (80, 250, 80 + LSC, 250 + LSC)]
            ok = [c for c in cands if c[1] >= CARD_TOP and c[3] <= cap_top - 30 and clear(c, l[0], l[1])
                  and not zone.hits(np.ones((c[3] - c[1], c[2] - c[0])), c[0], c[1])]
            if not ok:
                raise SafeZoneError(f"fx: no room for the logo at {l[0]:.2f}s without covering the face")
            box = ok[0]; s_ = box[2] - box[0]
            l += [box, _shadow(box, round(s_ * 0.22), W, H, blur=14, alpha=120, dy=8),
                  LOGO if s_ == LS else LOGO.resize((s_, s_), Image.LANCZOS)]
        log.append(f"logo pops at " + ", ".join(f"{l[0]:.2f}s" for l in logos))

    # --- render the picture
    state, cstate = {}, {}

    def card_frame(c, fi, state=state):
        k = fi - c["f0"]
        if "img" in c:
            p = k / max(1, c["f1"] - c["f0"] - 1); z = 1 + (c["zend"] - 1) * (p * p * (3 - 2 * p))
            im = c["img"]; iw, ih = im.size; vw, vh = iw / z, ih / z
            fx_, fy_ = c["fc"]; x0 = min(max(0, (iw - vw) * fx_ / iw), iw - vw); y0 = min(max(0, (ih - vh) * fy_ / ih), ih - vh)
            return im.resize((c["w"], c["h"]), Image.BICUBIC, box=(x0, y0, x0 + vw, y0 + vh))
        n = c["w"] * c["h"] * 3
        if state.get("c") is not c:
            if state.get("p"):
                state["p"].kill()
            state.update(c=c, p=subprocess.Popen([media.FF, "-v", "error", "-i", c["f"], "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                                 stdout=subprocess.PIPE, stdin=subprocess.DEVNULL), last=None)
        raw = state["p"].stdout.read(n)
        if len(raw) < n:
            raw = state["last"]
        state["last"] = raw
        return Image.frombuffer("RGB", (c["w"], c["h"]), raw)

    out = os.path.join(work, "fx.mov")
    dec = subprocess.Popen([media.FF, "-v", "error", "-i", base, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    enc = subprocess.Popen([media.FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv420p", out],
                           stdin=subprocess.PIPE)
    last = None
    for fi in range(NF):
        raw = dec.stdout.read(W * H * 3)
        if len(raw) < W * H * 3:
            raw = last
        last = raw; t = fi / FPS
        fr = Image.frombuffer("RGB", (W, H), raw)
        z, x0, y0 = view(t)
        if z > 1.0:
            fr = fr.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + W / z, y0 + H / z))
        elif z < 1.0:
            bg = fr.resize((W // 8, H // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR)
            bg = Image.eval(bg, lambda v: int(v * 0.72))
            bg.paste(fr.resize((round(W * z), round(H * z)), Image.BILINEAR), (round(-x0 * z), round(-y0 * z)))
            fr = bg
        cw_ = next((c for c in cuts if c["f0"] <= fi < c["f1"]), None)
        if cw_:
            fr = card_frame(cw_, fi, cstate)
        fr = fr.convert("RGBA")
        c = next((c for c in cards if c["f0"] <= fi < c["f1"]), None)
        if c:
            fr = Image.alpha_composite(fr, c["shadow"]); fr.paste(card_frame(c, fi), c["box"][:2], c["mask"])
        l = next((l for l in logos if l[0] <= t < l[1]), None)
        if l:
            a, b, LBOX, LSH, LIM = l; u = (t - a) / 0.28; LS_ = LIM.size[0]
            s = 1.0 if u >= 1 else max(0.05, 1 + 2.70158 * (u - 1) ** 3 + 1.70158 * (u - 1) ** 2)   # ease-out-back pop
            op = min(1.0, (b - t) / 0.18)
            im = LIM if abs(s - 1) < 1e-3 else LIM.resize((max(2, round(LS_ * s)),) * 2, Image.BICUBIC)
            if op < 1:
                im = im.copy(); im.putalpha(Image.eval(im.getchannel("A"), lambda v: int(v * op)))
            if s >= 0.999 and op >= 1:
                fr = Image.alpha_composite(fr, LSH)
            cx, cy = (LBOX[0] + LBOX[2]) // 2, (LBOX[1] + LBOX[3]) // 2
            fr.alpha_composite(im, (cx - im.size[0] // 2, cy - im.size[1] // 2))
        if title is not None and t < TITLE_END:
            fr = Image.alpha_composite(fr, title)
        enc.stdin.write(fr.convert("RGB").tobytes())
    enc.stdin.close(); enc.wait(); dec.kill()
    for st_ in (state, cstate):
        if st_.get("p"):
            st_["p"].kill()
    print("fx: " + "; ".join(log) + f" -> {out}")
    json.dump({"title_end": TITLE_END, "cards": [[c["f0"] / FPS, c["f1"] / FPS] for c in cards],
               "logos": [l[:2] for l in logos], "cutaways": [[c["f0"] / FPS, c["f1"] / FPS] for c in cuts], "zoom": zplan}, open(os.path.join(work, "fx.json"), "w"))
    return out
