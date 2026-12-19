"""Stage 4a: the picture under the captions -> work/composed.mov  (only when the project has a scenes.toml)

What it builds, scene by scene:
- a background: a 2x2 grid of pictures, one picture, or an app demo recording played full screen
  (slid up by `offset` px so the app's key content, the caption line and the cutout each get their own space;
  past the recording's end the app's own edge colour continues);
- the speaker's green-screen cutout at a spot: "hook" (centred, bigger, tight under the title), "LL"/"LR"
  (low left/right: over the ground of the top picture and the top of the bottom one), "TR" (top right,
  above the button column), [x, y], or "none" (voice-over only: the background plays alone);
- the hook title (until the first section header) and numbered section headers.

Every placement is checked: no cutout box, title or header may touch the red zone, and no cutout box may
overlap any caption. The key is checked too: on several frames the green screen must come out fully
transparent, or the stage fails. (A faint teal screen once stayed ~40% visible with a fixed-threshold key.)

scenes.toml (in the project folder):

    [layout]
    pins = "~/.../pins"              # grid pictures: <name>.jpg
    demos = "~/.../app demos"   # app recordings and stills
    title = ["10/10 Things To Do With", "Your Friends This Thanksgiving", "(Dad Lore Edition)"]
    crop_x = [200, 880]              # optional: source columns / first and last row the cutout may use, e.g. to
    crop_top = 420                   # keep out a title, text or buttons burned into the footage
    crop_bottom = 1580

    key = "person"                   # footage WITHOUT a green screen: cut the speaker out with Apple Vision person
                                     # segmentation (largest shape only, edge hardened, flicker smoothed); default "green"

    [[scene]]
    at = "these are"                 # full = true: the talking head as filmed, full screen (no background, no cutout)
    full = true

    [[scene]]
    at = "10 out of 10"              # where it starts: the first words of that moment, matched in order
    grid = ["thrift_11", "thrift_3", "gravy_9", "friendstable_9"]
    spot = "hook"

    [[scene]]
    at = "thrift store thanksgiving"
    grid = ["thrift_2", "thrift_7", "thrift_10", "thrift_0"]
    spot = "LR"
    header = "1. Thrift Store Thanksgiving"   # shown until the next scene that sets header ("" = none)

    [[scene]]
    at = "on this trip"
    video = "1 download from app store.mp4"   # in `demos`; start = 5.6, speed = 0.5, offset = 170
    start = 5.6
    offset = 170
    spot = [475, 830]
"""
import json
import os
import subprocess
import tomllib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import media
from .captions import Style
from .config import SafeZone
from .words import norm

HEADER_BOTTOM = 372          # a cutout's box may start no higher than this (head under the section header)


# --------------------------------------------------------------------------- key
def screen_level(frame):
    """How much greener than red the screen is, from the top corners of a source frame."""
    f = frame.astype(np.float32)
    patch = np.concatenate([f[:120, :120].reshape(-1, 3), f[:120, -120:].reshape(-1, 3)])
    return float(np.median(patch[:, 1] - patch[:, 0]))


def _box(a, k):
    p = k // 2
    for ax in (0, 1):
        a = np.pad(a, [(p, p) if i == ax else (0, 0) for i in (0, 1)], mode="edge")
        c = np.cumsum(a, axis=ax, dtype=np.float64)
        c = np.concatenate([np.zeros_like(c.take([0], axis=ax)), c], axis=ax)
        a = (c.take(range(k, c.shape[ax]), axis=ax) - c.take(range(0, c.shape[ax] - k), axis=ax)) / k
    return a


def _blur4(a, w, h, rad):
    sm = np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w // 4, h // 4), Image.BILINEAR), np.float32)
    sm = _box(_box(sm, 2 * rad + 1), 2 * rad + 1).astype(np.float32)
    return np.asarray(Image.fromarray(sm, "F").resize((w, h), Image.BILINEAR), np.float32)


def cutout(rgb, level):
    """Key on green-minus-red, with thresholds set from this screen's own level: works for bright green and for
    faint, recompressed teal screens. Small holes (where a phone's own green-screen effect ate a hair highlight)
    are filled and recoloured from the hair around them; no pixel is left greener than its red/blue."""
    f = rgb.astype(np.float32); r, g, b = f[..., 0], f[..., 1], f[..., 2]
    lo, hi = 0.5 * level, 0.78 * level
    al = 1 - np.clip((g - r - lo) / (hi - lo), 0, 1)
    h, w = al.shape
    small = Image.fromarray((al * 255).astype(np.uint8)).resize((w // 4, h // 4), Image.BILINEAR) \
        .filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    closed = np.asarray(small.resize((w, h), Image.BILINEAR), np.float32) / 255
    tint = np.clip((g - r - 0.26 * level) / (0.28 * level), 0, 1)
    fill = np.maximum(np.clip(closed - al, 0, 1), tint * closed)
    solid = al ** 3
    wsum = _blur4(solid, w, h, 3) + 1e-3
    near = [_blur4(c * solid, w, h, 3) / wsum for c in (r, g, b)]
    r, g, b = [c * (1 - fill) + n * fill for c, n in zip((r, g, b), near)]
    m = Image.fromarray((np.maximum(al, closed) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)) \
        .filter(ImageFilter.GaussianBlur(0.8))
    g = np.minimum(g, (r + b) / 2 + 6)
    return Image.fromarray(np.dstack([r, g, b, np.asarray(m, np.float32)]).clip(0, 255).astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------- person key (no green screen)
SEG_BIN = os.path.expanduser("~/.ugc-editor/bin/segment")


def _seg_bin():
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools", "segment.swift")
    if not os.path.exists(SEG_BIN) or os.path.getmtime(SEG_BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(SEG_BIN), exist_ok=True)
        print("   compiling the person segmenter (one time)...")
        subprocess.run(["swiftc", "-O", src, "-o", SEG_BIN], check=True, capture_output=True)
    return SEG_BIN


def person_mattes(work, cut, frames, W, H):
    """{frame index: float matte 0-1 at W x H} for the given cut frames, via Apple Vision person segmentation.
    Cleaned: only the largest shape is kept (drops lamps, fans and other people), the edge is hardened so held
    products stay solid, and each matte is blended 35% with the previous frame's to stop edge flicker."""
    from scipy import ndimage
    fd, md = os.path.join(work, "segframes"), os.path.join(work, "segmattes")
    for d in (fd, md):
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
    want = sorted(set(frames))
    paths = []
    for n, fr in enumerate(_frames(cut, W, H)):
        if n in frames:
            p = os.path.join(fd, f"{n:05d}.png"); Image.fromarray(fr).save(p, compress_level=1); paths.append(p)
    from .fx import _face_bin
    heads = {}                                                # no matte above the hair line: a lamp or fan touching the
    for i in range(0, len(paths), 60):                        # head would otherwise join the "largest shape"
        subprocess.run([_seg_bin(), md] + paths[i:i + 60], check=True, capture_output=True)
        res = subprocess.run([_face_bin()] + paths[i:i + 60], capture_output=True, text=True).stdout
        for line in res.splitlines():
            p = line.split()
            if len(p) == 5:
                brow, chin = int(p[1]), int(p[2])
                heads[int(os.path.basename(p[0])[:5])] = max(0, brow - round(0.95 * (chin - brow)))
    out, prev = {}, None
    for n in want:
        p = os.path.join(md, f"{n:05d}.png")
        if not os.path.exists(p):
            raise SystemExit(f"LAYOUT FAIL: person segmentation found nobody in cut frame {n}")
        a = np.asarray(Image.open(p).convert("L"), np.float32) / 255
        top = heads.get(n, heads.get(n - 1)) or 0
        solid = np.nonzero((a >= 0.97).sum(1) > 20)[0]        # Vision is sure of the person (1.0) and unsure of a
        if len(solid):                                        # fan or lamp above the head (0.5-0.8): nothing above
            top = max(top, int(solid[0]) - 10)                # the first solid row stays
        if top:
            a = a.copy(); a[:top] = 0
        lab, k = ndimage.label(a > 0.35)
        if k > 1:
            sizes = ndimage.sum(np.ones_like(a), lab, range(1, k + 1))
            keep = ndimage.binary_dilation(lab == 1 + int(np.argmax(sizes)), iterations=6)
            a = a * keep
        a = np.clip((a - 0.2) / 0.45, 0, 1)
        if prev is not None and n - 1 in out:
            a = 0.65 * a + 0.35 * prev
        out[n] = prev = a
    for d in (fd, md):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
    return out


def person_cutout(rgb, matte):
    m = Image.fromarray((matte * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    return Image.fromarray(np.dstack([rgb, np.asarray(m)]).astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------- backgrounds
def _cover(img, w, h):
    img = img.convert("RGB"); s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _grid(names, pins, W, H):
    g = Image.new("RGB", (W, H))
    for i, n in enumerate(names):
        p = os.path.join(pins, n if os.path.splitext(n)[1] else n + ".jpg")
        g.paste(_cover(Image.open(p), W // 2, H // 2), ((i % 2) * W // 2, (i // 2) * H // 2))
    return g


def _video(path, start, speed, offset, dur, W, H, FPS, cover=False):
    """Demo recording, full width, slid up by `offset` px; rows past its end continue its own edge colour.
    cover=True (camera b-roll): fill the frame, centre-cropped, phone rotation applied."""
    if cover:
        h = H
        vf = f"setpts=PTS/{speed},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}"
    else:
        w0, h0 = map(int, media.run([media.FP, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height", "-of", "csv=p=0:s=x", path]).stdout.strip().split("x")[:2])
        h = round(W * h0 / w0 / 2) * 2
        vf = f"setpts=PTS/{speed},fps={FPS},scale={W}:{h}:flags=lanczos"
    raw = subprocess.run([media.FF, "-v", "error", "-ss", f"{start}", "-t", f"{(dur + 0.1) * speed:.3f}", "-i", path, "-an",
                          "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    n = len(raw) // (W * h * 3)
    if n < dur * FPS - 2:
        raise SystemExit(f"LAYOUT FAIL: {os.path.basename(path)} from {start}s runs out after {n / FPS:.2f}s "
                         f"(needs {dur:.2f}s): start earlier or slow it with speed = 0.5")
    out = []
    for i in range(n):
        fr = np.frombuffer(raw, np.uint8, W * h * 3, i * W * h * 3).reshape(h, W, 3)[offset:offset + H]
        if len(fr) < H:
            fr = np.vstack([fr, np.repeat(fr[-1:], H - len(fr), axis=0)])
        out.append(Image.fromarray(fr))
    return out


# --------------------------------------------------------------------------- plan
def _starts(scenes, words):
    toks = [norm(w["w"]) for w in words]
    i, out = 0, []
    for sc in scenes:
        want = [norm(t) for t in sc["at"].replace("-", " ").split() if norm(t)]
        for j in range(i, len(toks)):
            if toks[j:j + len(want)] == want:
                out.append(0.0 if not out else words[j]["s"]); i = j + 1; break
        else:
            raise SystemExit(f'LAYOUT FAIL: scene at "{sc["at"]}": those words are not in the cut (after the previous scene)')
    return out


def _frames(path, W, H, every=1, scale=1):
    w, h = W // scale, H // scale
    p = subprocess.Popen([media.FF, "-v", "error", "-i", path, "-vf", f"select='not(mod(n\\,{every}))',scale={w}:{h}",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def layout(proj, cfg):
    sp = os.path.join(proj, "scenes.toml")
    if not os.path.exists(sp):
        print("layout: no scenes.toml, captions go straight over the cut"); return None
    work = os.path.join(proj, "work")
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    S = tomllib.load(open(sp, "rb")); L = S.get("layout", {}); scenes = S["scene"]
    if cfg.get("hook_title"):                                # a /trial or [[variant]] hook replaces the title
        L["title"] = list(cfg["hook_title"])
    pins = os.path.expanduser(L.get("pins", "")); demos = os.path.expanduser(L.get("demos", ""))
    scale, hook_scale = L.get("scale", 0.38), L.get("hook_scale", 0.48)
    clips = json.load(open(os.path.join(work, "clips.json"))); total = clips["total"]
    words = [w for c in clips["clips"] for w in c["out_words"]]
    from . import captions as C_
    caps = C_.plan(proj, cfg)
    zone = SafeZone.from_cfg(cfg)
    cut = os.path.join(work, "cut.mov")

    starts = _starts(scenes, words) + [total]
    for k, sc in enumerate(scenes):
        sc["t0"], sc["t1"] = starts[k], starts[k + 1]

    # ---- the screen and the speaker's height
    key = L.get("key", "green")                               # green | person (no green screen: Apple Vision)
    for sc in scenes:
        if sc.get("full"):                                    # the talking head as filmed, full screen
            sc["spot"] = "none"
    cx0, cx1 = L.get("crop_x", [0, W])                       # columns of the source the cutout may use
    min_top = L.get("crop_top", 0)                            # first source row the cutout may use (skips burned-in text)
    nf = round(total * FPS) + 2
    mattes, level = {}, 0.0
    if key == "person":
        need = [n for sc in scenes if sc.get("spot", "LL") != "none"
                for n in range(int(sc["t0"] * FPS + 1e-6), int(sc["t1"] * FPS + 1e-6) + 1)]
        mattes = person_mattes(work, cut, set(need), W, H)
        tops = [H] * nf
        for n, a in mattes.items():
            sub = a[min_top:, max(cx0, 48):min(cx1, W - 48)] > 0.5
            rows = np.nonzero(sub.sum(1) > 20)[0]
            if n < nf:
                tops[n] = min_top + int(rows[0]) if len(rows) else H
    else:
        first = next(_frames(cut, W, H, every=1000))
        level = screen_level(first)
        if level < 30:
            raise SystemExit(f"LAYOUT FAIL: the top corners don't look like a green screen (green-minus-red {level:.0f}); "
                             f'for footage without one set key = "person" in [layout]')
        tops = []
        for fr in _frames(cut, W, H, every=1, scale=4):
            fg = (fr[..., 1].astype(int) - fr[..., 0]) < 0.5 * level
            fg[:min_top // 4] = False                         # rows above crop_top (burned-in text) never count
            rows = np.nonzero(fg[:, max(cx0 // 4, 12):min(cx1 // 4, W // 4 - 12)].sum(1) > 5)[0]
            tops.append(4 * int(rows[0]) if len(rows) else H)
    tframe = lambda t0, t1: tops[int(t0 * FPS):max(int(t0 * FPS) + 1, int(t1 * FPS))]
    if key == "person":                                       # a raised hand or product must not set the crop
        used = sorted(t for n, t in enumerate(tops) if n in mattes)
        crop_top = max(min_top, (used[len(used) // 50] if used else H) - 12)
    else:
        crop_top = max(min_top, min(tops) - 12)
    src_h = L.get("crop_bottom", H) - crop_top                # crop_bottom: last source row the cutout may use

    # ---- text
    TS = dict(cfg["captions"]); TS.update(size=L.get("title_size", 60))
    HS = dict(cfg["captions"]); HS.update(size=L.get("header_size", 64))
    tst, hst = Style(TS), Style(HS)
    title = [tst.image(t) for t in L.get("title", [])]
    title_y = L.get("title_y", 222); header_y = L.get("header_y", 330)
    ty = title_y
    title_at = []
    for im in title:
        title_at.append(((W - im.width) // 2, ty)); ty += im.height - 2 * tst.pad + 8
    title_bottom = ty - 8 + tst.pad
    hdr_at = {}
    cur = None
    for sc in scenes:
        if "header" in sc:
            cur = sc["header"] or None
        sc["hdr"] = cur
        if cur and cur not in hdr_at:
            im = hst.image(cur); hdr_at[cur] = (im, ((W - im.width) // 2, header_y - im.height // 2))
    title_end = next((sc["t0"] for sc in scenes if sc["hdr"]), next((sc["t0"] for sc in scenes if sc.get("spot", "LL") not in ("hook",) and not sc.get("full")), total))
    for im, (x, y) in zip(title, title_at):
        zone.check(np.asarray(im)[:, :, 3], x, y, "hook title line")
    for h, (im, (x, y)) in hdr_at.items():
        zone.check(np.asarray(im)[:, :, 3], x, y, f'header "{h}"')

    # ---- cutout placement
    cap_top = min(c["y"] for c in caps) if caps else H
    for k, sc in enumerate(scenes):
        spot = sc.get("spot", "LL"); s = hook_scale if spot == "hook" else scale
        if spot == "none":                                    # voice-over: no cutout in this scene
            sc["xy"], sc["size"], sc["src_rows"] = None, None, 0
            continue
        w = round((cx1 - cx0) * s); full = round(src_h * s)
        if spot == "hook":
            head = min(tframe(sc["t0"], sc["t1"]) or [crop_top]) - crop_top
            x, y = (W - w) // 2 + round((cx0 + cx1 - W) / 2 * s), round(title_bottom + 14 - head * s) if title else 380
            limit = cap_top - 2
        elif spot in ("LL", "LR"):
            x = 46 if spot == "LL" else 885 - w
            y = max(HEADER_BOTTOM + 8, cap_top - 2 - full); limit = cap_top - 2
        elif spot == "TR":
            x, y, limit = 1032 - w, 217, 957
        else:
            x, y = spot; limit = cap_top - 2 if y < cap_top else H
        h = min(full, limit - y)
        if h < round(src_h * s * 0.45):
            raise SystemExit(f'LAYOUT FAIL: scene "{sc["at"]}": only {h}px of cutout fits at {spot}')
        sc["xy"], sc["size"], sc["src_rows"] = (x, y), (w, h), round(h / s)
        zone.check_box((x, y, x + w, y + h), f'cutout in scene "{sc["at"]}"')
        for c in caps:
            if c["s"] < sc["t1"] and c["e"] > sc["t0"]:
                kx0, ky0 = c["x"] + 10, c["y"] + 10
                kx1, ky1 = c["x"] + c["w"] - 10, c["y"] + c["h"] - 10
                if x < kx1 and x + w > kx0 and y < ky1 and y + h > ky0:
                    raise SystemExit(f'LAYOUT FAIL: cutout in scene "{sc["at"]}" overlaps caption "{c["text"]}"')

    # ---- backgrounds
    broll = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(proj))), "broll")
    for sc in scenes:
        if sc.get("full"):
            sc["bg"] = None
        elif "video" in sc and not os.path.exists(os.path.join(demos, sc["video"])) \
                and os.path.exists(os.path.join(broll, sc["video"])):      # the campaign's own b-roll
            sc["bg"] = _video(os.path.join(broll, sc["video"]), sc.get("start", 0), sc.get("speed", 1.0),
                              sc.get("offset", 0), sc["t1"] - sc["t0"], W, H, FPS, cover=True)
        elif "grid" in sc:
            sc["bg"] = _grid(sc["grid"], pins, W, H)
        elif "image" in sc:
            sc["bg"] = _cover(Image.open(os.path.join(demos or pins, sc["image"])), W, H)
        elif "video" in sc:
            sc["bg"] = _video(os.path.join(demos, sc["video"]), sc.get("start", 0), sc.get("speed", 1.0),
                              sc.get("offset", 0), sc["t1"] - sc["t0"], W, H, FPS, cover=sc.get("fit") == "cover")
        else:
            raise SystemExit(f'LAYOUT FAIL: scene "{sc["at"]}" needs grid, image or video')

    # ---- compose
    out = os.path.join(work, "composed.mov")
    enc = subprocess.Popen([media.FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "14", "-preset", "fast",
                            "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    k = 0; leftover = 0.0; n = 0
    for fr in _frames(cut, W, H):
        t = n / FPS
        while k + 1 < len(scenes) and t >= scenes[k + 1]["t0"] - 1e-6:
            k += 1
        sc = scenes[k]
        bg = sc["bg"]
        if bg is None:                                        # full: the talking head as filmed
            frame = Image.fromarray(fr.copy())
        else:
            frame = (bg[min(int((t - sc["t0"]) * FPS + 1e-6), len(bg) - 1)] if isinstance(bg, list) else bg).copy()
        if sc["xy"] is not None and key == "person":
            m = mattes.get(n, mattes.get(n - 1))
            if m is None:
                raise SystemExit(f"LAYOUT FAIL: no person matte for cut frame {n}")
            rows = slice(crop_top, crop_top + sc["src_rows"])
            spk = person_cutout(fr[rows, cx0:cx1], m[rows, cx0:cx1])
            spk = spk.resize(sc["size"], Image.LANCZOS); frame.paste(spk, sc["xy"], spk)
        elif sc["xy"] is not None:
            spk = cutout(fr[crop_top:crop_top + sc["src_rows"], cx0:cx1], level)
            if n % 90 == 0:                                   # the screen must be fully gone
                a = np.asarray(spk)[..., 3]
                leftover = max(leftover, float(a[:40, :40].max()), float(a[:40, -40:].max()))
            spk = spk.resize(sc["size"], Image.LANCZOS); frame.paste(spk, sc["xy"], spk)
        if t < title_end:
            for im, xy in zip(title, title_at):
                frame.paste(im, xy, im)
        if sc["hdr"]:
            im, xy = hdr_at[sc["hdr"]]; frame.paste(im, xy, im)
        enc.stdin.write(frame.tobytes()); n += 1
    enc.stdin.close(); enc.wait()
    if leftover > 8:
        raise SystemExit(f"LAYOUT FAIL: the green screen is still {leftover / 2.55:.0f}% visible in the cutout's corners")
    json.dump({"composed": out, "screen_level": round(level, 1), "crop_top": crop_top,
               "scenes": [{"at": sc["at"], "t0": round(sc["t0"], 3), "full": bool(sc.get("full")), "xy": sc["xy"], "size": sc["size"],
                           "header": sc["hdr"]} for sc in scenes]},
              open(os.path.join(work, "layout.json"), "w"), indent=1)
    print(f"layout: {len(scenes)} scenes, {n} frames, screen level {level:.0f} (key thresholds "
          f"{0.5 * level:.0f}-{0.78 * level:.0f}), crop top {crop_top}px, screen left in corners {leftover / 2.55:.1f}%; "
          f"cutouts, title and headers clear of the red zone and the captions")
    return out
