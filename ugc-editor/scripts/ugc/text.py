"""Text drawing for everything burned into a video (captions, titles, headers).

House rules: TikTok Sans (TikTok's "Classic" text font), no outline, and emoji are ALWAYS Apple's
(Apple Color Emoji, drawn by tools/emoji.swift through CoreText so skin tones, families, flags and
keycaps come out right). Text runs are drawn with Pillow; emoji are pasted in as images, sized to the
font and centred on the letters.
"""
import os
import subprocess

import regex
from PIL import Image, ImageDraw, ImageFont

from . import config

TOOLS = os.path.join(os.path.dirname(__file__), "..", "..", "tools")
EMOJI_BIN = os.path.join(config.USER_DIR, "bin", "emoji")
EMOJI_DIR = os.path.join(config.USER_DIR, "emoji")
APPLE = "/System/Library/Fonts/Apple Color Emoji.ttc"
SRC_PX = 160                                   # emoji are drawn once at this size and scaled down
GAP = 0.06                                     # space each side of an emoji, x font size

_EMOJI_CP = regex.compile(r"[\p{Extended_Pictographic}\p{Regional_Indicator}⃣️]")
_cache = {}


def is_emoji(cluster):
    if not _EMOJI_CP.search(cluster):
        return False
    # digits/#/* only count with the emoji presentation or keycap mark
    return not (cluster[0] in "0123456789#*" and "⃣" not in cluster and "️" not in cluster)


def runs(text):
    """[(is_emoji, str)] with neighbouring text merged."""
    out = []
    for c in regex.findall(r"\X", text):
        e = is_emoji(c)
        if out and not e and not out[-1][0]:
            out[-1] = (False, out[-1][1] + c)
        else:
            out.append((e, c))
    return out


def has_emoji(text):
    return any(e for e, _ in runs(text))


def _tool():
    src = os.path.join(TOOLS, "emoji.swift")
    if not os.path.exists(EMOJI_BIN) or os.path.getmtime(EMOJI_BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(EMOJI_BIN), exist_ok=True)
        subprocess.run(["swiftc", "-O", src, "-o", EMOJI_BIN], check=True, capture_output=True)
    return EMOJI_BIN


def _source(cluster):
    """The emoji at SRC_PX tall, cropped to what's drawn. Apple Color Emoji only."""
    name = "-".join(f"{ord(ch):x}" for ch in cluster)
    png = os.path.join(EMOJI_DIR, name + ".png")
    if not os.path.exists(png):
        os.makedirs(EMOJI_DIR, exist_ok=True)
        try:
            subprocess.run([_tool(), EMOJI_DIR, str(SRC_PX)], input=f"{name}\t{cluster}\n", text=True,
                           check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            if not os.path.exists(APPLE):
                raise SystemExit("Apple Color Emoji isn't available on this computer (emoji need macOS).")
            im = Image.new("RGBA", (SRC_PX * 4, SRC_PX), (0, 0, 0, 0))   # fallback: single glyphs only
            ImageDraw.Draw(im).text((0, 0), cluster, font=ImageFont.truetype(APPLE, SRC_PX), embedded_color=True)
            im.save(png)
    im = Image.open(png).convert("RGBA")
    box = im.getbbox()
    return im.crop(box) if box else im


def emoji_image(cluster, font):
    """The emoji scaled to sit with this font's letters (about the font size tall)."""
    key = (cluster, font.size)
    if key not in _cache:
        src = _source(cluster)
        h = max(1, round(font.size * 0.92))
        _cache[key] = src.resize((max(1, round(src.width * h / src.height)), h), Image.LANCZOS)
    return _cache[key]


def _advance(cluster, font):
    return emoji_image(cluster, font).width + 2 * round(font.size * GAP)


def length(font, text, stroke=0):
    return sum(_advance(s, font) if e else font.getlength(s) for e, s in runs(text)) + 2 * stroke


def bbox(font, text, stroke=0):
    """Like font.getbbox(text) (drawn at (0, 0), anchor 'la'), with emoji included."""
    l, t, r, b = font.getbbox(text if not has_emoji(text) else "H", stroke_width=stroke)
    if has_emoji(text):
        l, r = -stroke, length(font, text, stroke) - stroke
        cap = font.getbbox("H")
        mid = (cap[1] + cap[3]) / 2
        for e, s in runs(text):
            if e:
                h = emoji_image(s, font).height
                t, b = min(t, int(mid - h / 2)), max(b, int(mid + h / 2) + 1)
            else:
                tb = font.getbbox(s, stroke_width=stroke)
                t, b = min(t, tb[1]), max(b, tb[3])
    return int(l), int(t), int(r), int(b)


def draw(im, xy, text, font, fill, stroke_width=0, stroke_fill=None, silhouette=False):
    """Draw text at xy (anchor 'la') on an RGBA image. silhouette=True draws emoji as solid `fill`
    shapes (for drop shadows)."""
    d = ImageDraw.Draw(im)
    x, y = xy
    cap = font.getbbox("H")
    mid = y + (cap[1] + cap[3]) / 2
    for e, s in runs(text):
        if not e:
            d.text((x, y), s, font=font, fill=fill, stroke_width=stroke_width,
                   stroke_fill=stroke_fill if stroke_width else None)
            x += font.getlength(s)
            continue
        em = emoji_image(s, font)
        x += round(font.size * GAP)
        if silhouette:
            shape = Image.new("RGBA", em.size, tuple(fill)[:3] + (0,))
            shape.putalpha(em.getchannel("A").point(lambda a: a * (tuple(fill) + (255,))[3] // 255))
            em = shape
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        layer.paste(em, (round(x), round(mid - em.height / 2)))
        im.alpha_composite(layer)
        d = ImageDraw.Draw(im)
        x += em.width + round(font.size * GAP)
    return im
