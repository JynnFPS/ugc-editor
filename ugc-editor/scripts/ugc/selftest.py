"""ugc selftest: make a talking test clip (macOS `say` + a moving test picture, with pauses and a retake),
edit it end to end, and check the house rules. No footage needed; about 2-3 minutes.

  ugc selftest [--keep]       --keep leaves the test project in ~/.ugc-editor/selftest

Checks: install (doctor), text (TikTok Sans, no outline, Apple emoji), the whole edit (ingest, words, cut,
captions, render), pauses left, retake dropped, lip sync, loudness, every word kept, red zone, and the
performance log. Exit code 1 if anything fails.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np

from . import config

DIR = os.path.join(config.USER_DIR, "selftest")
# [[slnc N]] = N ms of silence. Sentence 2 is said twice: the first take is cut off (a retake).
SCRIPT = ("Here is a quick test of the editor. [[slnc 900]] It should cut every pause, [[slnc 700]] "
          "It should cut every pause, even in the middle of a sentence, [[slnc 600]] and keep every single word. "
          "[[slnc 800]] Captions stay low, in the center, and never touch the app buttons.")
SPOKEN = ("Here is a quick test of the editor. It should cut every pause, even in the middle of a sentence, "
          "and keep every single word. Captions stay low, in the center, and never touch the app buttons.")


class Report:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append((name, bool(ok), detail))
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)
        return ok


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def make_clip(d):
    aiff, mov = os.path.join(d, "voice.aiff"), os.path.join(d, "raw", "selftest.mov")
    os.makedirs(os.path.dirname(mov), exist_ok=True)
    r = _run(["say", "-r", "185", "-o", aiff, SCRIPT])
    if r.returncode:
        raise SystemExit("selftest needs macOS `say` to make its test voice")
    r = _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30",
              "-i", aiff, "-af", "apad=pad_dur=0.6,aformat=sample_rates=48000:channel_layouts=stereo",
              "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", mov])
    if r.returncode:
        raise SystemExit(f"couldn't make the test clip: {r.stderr[-300:]}")
    open(os.path.join(d, "script.txt"), "w").write(SPOKEN + "\n")
    return mov


def text_checks(R):
    from PIL import Image
    from . import captions, text as T
    cfg = config.load()
    C = cfg["captions"]
    R.check("captions font is TikTok Sans", "TikTokSans" in C["font"] and os.path.exists(config.path(C["font"])), C["font"])
    R.check("no black outline", C.get("stroke", 0) == 0, f"stroke {C.get('stroke')}")
    try:
        st = captions.Style(C)
        im = st.image("test 👍🏽")
        a = np.asarray(im.convert("RGBA")).astype(int)
        colour = ((np.abs(a[..., 0] - a[..., 1]) + np.abs(a[..., 1] - a[..., 2])) > 60) & (a[..., 3] > 200)
        R.check("emoji are Apple Color Emoji (in colour)", colour.sum() > 200, f"{int(colour.sum())} colour px")
    except SystemExit as e:
        R.check("emoji are Apple Color Emoji (in colour)", False, str(e))


def edit_checks(R, d):
    from .cli import cmd_new, _proj
    from . import ingest, words, cut, render, verify, media, perf
    raw = make_clip(d)
    proj = os.path.join(d, "edit")
    shutil.rmtree(proj, ignore_errors=True)
    cmd_new([proj, raw, "--script", os.path.join(d, "script.txt")])
    cfg = config.load(proj)
    src_len = media.duration(raw)
    try:
        ingest.ingest(proj, cfg); words.word_times(proj, cfg); cut.cut(proj, cfg)
        out = render.render(proj, cfg)
    except SystemExit as e:
        return R.check("full edit runs (ingest, words, cut, captions, render)", False, str(e))
    except Exception as e:
        return R.check("full edit runs (ingest, words, cut, captions, render)", False, f"{type(e).__name__}: {e}")
    R.check("full edit runs (ingest, words, cut, captions, render)", os.path.exists(out))
    work = os.path.join(proj, "work")
    clips = json.load(open(os.path.join(work, "clips.json")))
    total = clips["total"]
    R.check("dead space removed", total < src_len - 3.0, f"{src_len:.1f}s -> {total:.1f}s")
    ps = verify.pauses(work, cfg)
    R.check(f"no pauses >= {cfg['cuts']['max_pause']}s left", not ps, f"{len(ps)} left" if ps else "")
    said = " ".join(w["w"] for c in clips["clips"] for w in c["out_words"]).lower()
    R.check("retake dropped (sentence said once)", said.count("it should cut every pause") == 1)
    lags, bad = verify.sync(work, clips["clips"], cfg["video"]["fps"])
    R.check("lip sync within one frame", not bad,
            f"worst {max(map(abs, lags)) * 1000 if lags else 0:.0f} ms over {len(lags)} pieces")
    eb = media.run([media.FF, "-nostats", "-i", out, "-af", "ebur128", "-f", "null", "-"]).stderr
    import re
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)[-1])
    R.check("loudness about -14 LUFS", abs(I - cfg["audio"]["loudness"]) <= 1.0, f"{I} LUFS")
    ratio, diffs = verify.words_check(out, clips["clips"], cfg, fast=True)
    R.check("every word kept (re-transcribed)", ratio >= 0.9, f"match {ratio}")
    caps = json.load(open(os.path.join(work, "captions.json")))
    sizes = {len(c.get("text", "").split()) for c in caps}
    R.check("captions 2-3 words (1 only when unavoidable)", sizes <= {1, 2, 3}, f"sizes {sorted(sizes)}")
    from PIL import Image
    zone = config.SafeZone.from_cfg(cfg)
    hits = sum(zone.hits(np.asarray(Image.open(c["png"]).convert("RGBA"))[:, :, 3], c["x"], c["y"]) > 0
               for c in caps if os.path.exists(c.get("png", "")))
    R.check("captions clear of the red zone", hits == 0, f"{hits} of {len(caps)} touch it" if hits else f"{len(caps)} checked")
    c = perf.db()
    n = c.execute("select count(*) from exports where file=?", (out,)).fetchone()[0]
    c.execute("delete from exports where file=?", (out,)); c.commit(); c.close()
    R.check("export logged to the performance database", n == 1)
    from . import hooks
    cases = {"Physics students!!! this website is a DREAM": "callout", "POV: it's 3am and the exam is at 8": "POV",
             "Keep watching to see how to study better": "open loop", "Want 80%+ in Physics?": "question",
             "3 AI tools that helped me graduate": "list", "You walk into the exam hall and blank": "you scenario",
             "#ad study smarter": None}
    bad = [h for h, k in cases.items() if k and hooks.kind(h) != k]
    from . import audio
    h = lambda c, b, up=0, dn=0: dict(countries=c, best=b, per_day=None, up=up, down=dn, new=0)
    up = {"tiktok": True, "added": "2026-01-01", "history": {"2026-01-01": h(1, 9), "2026-01-06": h(4, 2, up=3)}}
    dn = {"tiktok": True, "added": "2026-01-01", "history": {"2026-01-01": h(5, 1), "2026-01-06": h(2, 7, dn=2)}}
    R.check("trending momentum: rising vs fading", audio.momentum(up) == "rising" and audio.momentum(dn) == "fading",
            f"{audio.momentum(up)} / {audio.momentum(dn)}")
    R.check("hook types and paid posts recognised", not bad and hooks.PAID.search("#ad study smarter")
            and not hooks.PAID.search("study smarter, not harder"), ", ".join(bad))


def main(args):
    R = Report()
    print("install:")
    from . import doctor
    try:
        res = doctor.checks()
        for k in ("ffmpeg", "python env"):
            if k in res:
                R.check(k, res[k][0], res[k][1])
    except Exception as e:
        R.check("doctor", False, str(e))
    print("text:")
    text_checks(R)
    print("edit (a generated test clip):")
    shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
    edit_checks(R, DIR)
    if "--keep" not in args:
        shutil.rmtree(DIR, ignore_errors=True)
    failed = [r for r in R.rows if not r[1]]
    print(f"\n{len(R.rows) - len(failed)}/{len(R.rows)} passed" + (f"; FAILED: {', '.join(r[0] for r in failed)}" if failed else ""))
    if failed:
        sys.exit(1)
