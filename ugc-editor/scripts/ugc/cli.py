"""ugc: UGC short-form editor.

  ugc new <Client>/raw/<clip> [<clip> ...]     make a project in <Client>/edits/<clip name> (several clips are joined in order)
  ugc new <project dir> <raw video> [--script script.txt]   or anywhere you like
  ugc ingest <project>        30 fps / 1080x1920 rebuild + loudness
  ugc words <project>         WhisperX word times -> work/words.json + edit.txt
  ugc cut <project>           zero-dead-space cut from words + loudness -> work/cut.mov
  ugc captions <project>      plan captions, check them against the red zone (no render)
  ugc layout <project>        scenes.toml: picture grids / app demos, green-screen cutout, hook title, headers
  ugc preview <project>       quick check: cut + captions only, half size, in seconds -> out/<name>_preview.mp4
  ugc render <project>        captions + audio chain (+ music) -> out/<name>.mp4
  ugc variants <project>      render each [[variant]] in project.toml (e.g. other hook titles) as out/<name>_<label>.mp4
  ugc trial <project> "hook 1" "hook 2" ... [--music f]   trial reels: the same edit with 3-5 hook titles
  ugc perf accounts <Client> @acct | sync [<Client>] | report [<Client>]   what performs once posted
  ugc analyze [--json]        the Analyze page: your Instagram + TikTok stats, what works, base pay vs bonuses
  ugc hooks scan <niche> @creator ... | top | types | suggest   proven hooks: hooks of videos that beat their creator's normal
  ugc audio trending | add <file|reel link> | list | pick <project>   music library (trending + your own)
  ugc selftest                make a talking test clip, edit it, check every rule (no footage needed)
  ugc broll <project>         list b-roll clips (with descriptions) next to the transcript lines, for cutaways
  ugc compare <project>       this edit vs the researched creator (length, shot pace, words/s)
  ugc verify <project>        red-zone sheet, word check, sync check, loudness, pause scan
  ugc all <project>           ingest -> words -> cut -> render -> verify
  ugc batch <Client> [clips] [--jobs 2]   edit every new raw clip (or the ones named), several at a time
  ugc client <Name>           make a client folder: inbox/ raw/ broll/ assets/ references/ edits/ finished/
  ugc sort <Client> [--dry-run]   name + file everything in <Client>/inbox by what's said (--undo reverses)
  ugc ref <url> [--client Name | --to DIR]  download a reference reel (yt-dlp) + contact sheet + transcript
  ugc research <reel links | @handle> [--client Name] [-n 8]
                              pull Instagram reels (links, or an account's recent ones) and measure their editing
  ugc review [--notes]        review page for today's edits: play, approve, leave notes (--notes prints them)
  ugc deliver <Client> [--approved]   list the day's finished edits for upload (the /deliver command uploads them)
  ugc today [--install]       mirror every campaign's finished edits from today into ~/Desktop/Today's Work
  ugc cleanup [<Campaign>] [--apply]   what takes disk space; --apply deletes rebuildable work files only
  ugc doctor [--json]         check the install (ffmpeg, env, skill + slash-command links, settings, clients)
  ugc browser login <url>     open the editor's own browser so YOU can sign in (Pinterest, Instagram ...)
  ugc browser shot <url> [-o file.png]      screenshot a page with that signed-in browser
  ugc browser images <url> [--to DIR] [-n N] save the large images on a page (e.g. a Pinterest board)
"""
import os
import shutil
import sys

from . import config


def _proj(p):
    p = os.path.abspath(os.path.expanduser(p))
    if not os.path.isdir(p):
        raise SystemExit(f"no project folder {p}")
    return p


def cmd_new(args):
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--script")]
    full = [os.path.abspath(os.path.expanduser(a)) for a in pos]
    if full and all(os.path.isfile(a) for a in full):         # <Client>/raw/<clip> [more clips] -> <Client>/edits/<name>
        raws = full
        if os.path.basename(os.path.dirname(raws[0])) != "raw":
            raise SystemExit("usage: ugc new <Client>/raw/<clip> [<clip> ...]   or   ugc new <project dir> <video> [<video> ...]")
        name = os.path.splitext(os.path.basename(raws[0]))[0] + (f"+{len(raws) - 1}" if len(raws) > 1 else "")
        proj = os.path.join(os.path.dirname(os.path.dirname(raws[0])), "edits", name)
    elif len(full) >= 2:
        proj, raws = full[0], full[1:]
    else:
        raise SystemExit("usage: ugc new <Client>/raw/<clip> [<clip> ...]   or   ugc new <project dir> <video> [<video> ...] [--script script.txt]")
    for raw in raws:
        if not os.path.exists(raw):
            raise SystemExit(f"no such video: {raw}")
    os.makedirs(proj, exist_ok=True)
    for i, raw in enumerate(raws):                            # several clips are joined in this order by ingest
        link = os.path.join(proj, ("source" if len(raws) == 1 else f"source{i + 1}") + os.path.splitext(raw)[1].lower())
        if not os.path.lexists(link):
            os.symlink(raw, link)
    raw = " + ".join(raws)
    if "--script" in args:
        shutil.copy(os.path.expanduser(args[args.index("--script") + 1]), os.path.join(proj, "script.txt"))
    pt = os.path.join(proj, "project.toml")
    if not os.path.exists(pt):
        name = os.path.basename(proj)
        open(pt, "w").write(f'''# Overrides for this video. Any key from editor/rules.toml can be set here.
name = "{name}"

# [captions]
# center_y = 1478        # e.g. a client SOP with a different caption line

# [words.replace]        # brand-name fixes in the transcript
# "Lumee" = "Lumi"

# [audio]
# music = "~/Music/beds/calm.wav"
''')
    print(f"project {proj}\n  source -> {raw}")


def _quiet():
    """Hide library noise (torchcodec / pyannote / lightning) that means nothing for the editor."""
    import logging
    import warnings
    warnings.filterwarnings("ignore", message=r"(?s).*torchcodec")
    warnings.filterwarnings("ignore", module=r"(pyannote|lightning|pytorch_lightning|torchaudio|speechbrain|whisperx)")
    warnings.filterwarnings("ignore", category=UserWarning, module=r"torch")
    for n in ("whisperx", "lightning", "lightning.pytorch", "pytorch_lightning", "lightning_fabric", "pyannote", "speechbrain"):
        logging.getLogger(n).setLevel(logging.ERROR)
    os.environ.setdefault("PYTHONWARNINGS", "ignore")
    os.environ.setdefault("CT2_VERBOSE", "-1")              # ctranslate2: errors only (no "MPS is experimental")
    logging.disable(logging.WARNING)                        # library info/warning logs; the editor itself uses print


def main(argv=None):
    _quiet()
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__); return
    cmd, args = argv[0], argv[1:]
    if cmd == "new":
        return cmd_new(args)
    if cmd == "client":
        from . import organize; return organize.make_client(args[0])
    if cmd == "sort":
        from . import organize
        return organize.undo(args[0]) if "--undo" in args else organize.sort(args[0], config.load(), "--dry-run" in args)
    if cmd == "ref":
        from . import refs; return refs.main(args)
    if cmd == "batch":
        from . import batch; return batch.main(args)
    if cmd == "cleanup":
        from . import cleanup; return cleanup.main(args)
    if cmd == "deliver":
        from . import deliver; return deliver.main(args)
    if cmd == "review":
        from . import review; return review.main(args)
    if cmd == "today":
        from . import today; return today.main(args)
    if cmd == "doctor":
        from . import doctor; return doctor.main(args)
    if cmd == "research":
        from . import research; return research.main(args)
    if cmd == "browser":
        from . import web; return web.main(args)
    if cmd == "trial":
        from . import trial; return trial.main(args)
    if cmd == "analyze":
        from . import analyze; return analyze.main(args)
    if cmd == "perf":
        from . import perf; return perf.main(args)
    if cmd == "hooks":
        from . import hooks; return hooks.main(args)
    if cmd == "audio":
        from . import audio; return audio.main(args)
    if cmd == "selftest":
        from . import selftest; return selftest.main(args)
    if not args:
        raise SystemExit(f"usage: ugc {cmd} <project>")
    proj = _proj(args[0]); cfg = config.load(proj); rest = args[1:]
    steps = {
        "ingest": lambda: __import__("ugc.ingest", fromlist=["x"]).ingest(proj, cfg),
        "words": lambda: __import__("ugc.words", fromlist=["x"]).word_times(proj, cfg),
        "cut": lambda: __import__("ugc.cut", fromlist=["x"]).cut(proj, cfg),
        "captions": lambda: __import__("ugc.captions", fromlist=["x"]).plan(proj, cfg, report=True),
        "layout": lambda: __import__("ugc.layout", fromlist=["x"]).layout(proj, cfg),
        "render": lambda: __import__("ugc.render", fromlist=["x"]).render(proj, cfg),
        "compare": lambda: __import__("ugc.compare", fromlist=["x"]).main(proj, rest),
        "preview": lambda: __import__("ugc.render", fromlist=["x"]).render(proj, cfg, preview=True),
        "verify": lambda: __import__("ugc.verify", fromlist=["x"]).verify(proj, cfg, "--fast" in rest),
    }
    if cmd == "variants":
        vs = cfg.get("variant") or []
        if not vs:
            raise SystemExit('no [[variant]] in project.toml. Example:\n[[variant]]\nlabel = "B"\nfx = { title = "Another hook title" }')
        from . import render as R_
        base = cfg.get("name", os.path.basename(proj))
        for i, v in enumerate(vs):
            label = v.get("label") or chr(ord("A") + i)
            vc = config._merge(cfg, {k: x for k, x in v.items() if k != "label"})
            vc["name"] = f"{base}_hook{label}"
            print(f"--- variant {label}")
            R_.render(proj, vc)
        return
    if cmd == "broll":
        from . import broll; return broll.main(proj, cfg)
    if cmd == "all":
        for s in ("ingest", "words", "cut", "render", "verify"):
            if s == "words" and os.path.exists(os.path.join(proj, "work", "words.json")) and "--redo-words" not in rest:
                print("words: keeping existing work/words.json and edit.txt (--redo-words to redo)"); continue
            steps[s]()
        return
    if cmd not in steps:
        raise SystemExit(__doc__)
    steps[cmd]()


if __name__ == "__main__":
    main()
