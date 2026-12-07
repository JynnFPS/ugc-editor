"""Reference reels: ugc ref <url> [--to DIR] [--no-analyze]

Downloads an Instagram reel / TikTok / Short with yt-dlp (using the editor browser's signed-in session for
Instagram when there is one: `ugc browser login https://www.instagram.com` first), then writes next to it:
  sheet.jpg         one frame at every cut (scene change) so the edit's look and pacing can be read at a glance
  transcript.txt    WhisperX words with times
  stats.txt         length, number of cuts, average shot length, words per second
Folder: <Client>/references/<uploader>_<id>/ with --client, else <root>/references/<uploader>_<id>/
"""
import json
import os
import re
import tempfile

import numpy as np
from PIL import Image

from . import config, media

REF_ROOT = os.path.join(config.root(), "references")


def download(url, to=None, base=None):
    import yt_dlp
    cookie = None
    if "instagram.com" in url or "tiktok.com" in url:
        from . import web
        dom = "instagram.com" if "instagram.com" in url else "tiktok.com"
        if os.path.exists(web.PROFILE):
            cookie = os.path.join(tempfile.mkdtemp(), "cookies.txt")
            if not web.export_cookies(dom, cookie):
                cookie = None
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "merge_output_format": "mp4", "ffmpeg_location": os.path.dirname(media.FF), "writeinfojson": True}
    if cookie:
        opts["cookiefile"] = cookie
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
        slug = re.sub(r"[^\w.-]+", "_", f"{info.get('channel') or info.get('uploader_id') or info.get('uploader') or 'ref'}_{info['id']}")
        d = os.path.abspath(os.path.expanduser(to)) if to else os.path.join(base or REF_ROOT, slug)
        os.makedirs(d, exist_ok=True)
        y.params["outtmpl"] = {"default": os.path.join(d, "video.%(ext)s")}
        y.download([url])
    if cookie:
        os.remove(cookie)
    vid = next(os.path.join(d, f) for f in os.listdir(d) if f.startswith("video.") and not f.endswith(".json"))
    print(f"ref: {info.get('title') or info['id']} -> {vid}")
    return d, vid, info


def cuts(vid, thresh=0.3):
    out = media.run([media.FF, "-nostats", "-i", vid, "-vf", f"select='gt(scene,{thresh})',showinfo", "-f", "null", "-"]).stderr
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", out)]


_M, _ALIGN = [], {}


def _model():
    """WhisperX small, loaded once per run (research analyses many reels)."""
    if not _M:
        import whisperx
        _M.append(whisperx.load_model("small", "cpu", compute_type="int8"))
    return _M[0]


def analyze(d, vid):
    dur = media.duration(vid)
    cs = cuts(vid)
    times = [0.1] + [c + 0.1 for c in cs]
    tiles = []
    for t in times[:48]:
        raw = media.run([media.FF, "-v", "error", "-ss", f"{t:.2f}", "-i", vid, "-frames:v", "1", "-vf", "scale=216:384",
                         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], text=False).stdout
        if len(raw) == 216 * 384 * 3:
            tiles.append(Image.fromarray(np.frombuffer(raw, np.uint8).reshape(384, 216, 3)))
    cols = 8; rows = max(1, (len(tiles) + cols - 1) // cols)
    sh = Image.new("RGB", (cols * 216, rows * 384))
    for i, t in enumerate(tiles):
        sh.paste(t, ((i % cols) * 216, (i // cols) * 384))
    sh.save(os.path.join(d, "sheet.jpg"), quality=85)

    import whisperx
    audio = whisperx.load_audio(vid)
    res = _model().transcribe(audio, batch_size=8)
    lang = res.get("language", "en")
    try:
        if lang not in _ALIGN:
            _ALIGN[lang] = whisperx.load_align_model(language_code=lang, device="cpu")
        am, meta = _ALIGN[lang]
        res = whisperx.align(res["segments"], am, meta, audio, "cpu")
    except Exception:
        pass
    words = [w for s in res["segments"] for w in s.get("words", [])]
    with open(os.path.join(d, "transcript.txt"), "w") as f:
        for s in res["segments"]:
            f.write(f"[{s['start']:6.2f}-{s['end']:6.2f}] {s['text'].strip()}\n")
    stats = {"length_s": round(dur, 2), "cuts": len(cs), "avg_shot_s": round(dur / (len(cs) + 1), 2),
             "words": len(words), "words_per_s": round(len(words) / dur, 2) if dur else 0, "cut_times": [round(c, 2) for c in cs]}
    json.dump(stats, open(os.path.join(d, "stats.json"), "w"), indent=1)
    stats["segments"] = [{"start": s["start"], "end": s["end"], "text": s["text"].strip()} for s in res["segments"]]
    print(f"   {dur:.1f}s, {len(cs)} cuts (avg shot {stats['avg_shot_s']}s), {stats['words_per_s']} words/s")
    print(f"   sheet.jpg, transcript.txt, stats.json in {d}")
    return stats


def main(args):
    if not args or args[0].startswith("-"):
        print(__doc__); return
    to = args[args.index("--to") + 1] if "--to" in args else None
    base = None
    if "--client" in args:
        from .organize import client_dir
        base = os.path.join(client_dir(args[args.index("--client") + 1]), "references")
    d, vid, _ = download(args[0], to, base)
    if "--no-analyze" not in args:
        analyze(d, vid)
