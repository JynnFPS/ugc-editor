"""ugc: UGC short-form editor.

  ugc new <Client>/raw/<clip>                  make a project in <Client>/edits/<clip name>
  ugc new <project dir> <raw video> [--script script.txt]   or anywhere you like
  ugc ingest <project>        30 fps / 1080x1920 rebuild + loudness
  ugc words <project>         WhisperX word times -> work/words.json + edit.txt
  ugc cut <project>           zero-dead-space cut from words + loudness -> work/cut.mov
  ugc captions <project>      plan captions, check them against the red zone (no render)
  ugc layout <project>        scenes.toml: picture grids / app demos, green-screen cutout, hook title, headers
  ugc render <project>        captions + audio chain (+ music) -> out/<name>.mp4
  ugc verify <project>        red-zone sheet, word check, sync check, loudness, pause scan
  ugc all <project>           ingest -> words -> cut -> render -> verify
  ugc client <Name>           make a client folder: inbox/ raw/ broll/ assets/ references/ edits/ finished/
  ugc sort <Client> [--dry-run]   name + file everything in <Client>/inbox by what's said (--undo reverses)
  ugc ref <url> [--client Name | --to DIR]  download a reference reel (yt-dlp) + contact sheet + transcript
  ugc research <reel links | @handle> [--client Name] [-n 8]
                              pull Instagram reels (links, or an account's recent ones) and measure their editing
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
    if len(pos) == 1:                                         # <Client>/raw/<clip> -> <Client>/edits/<clip name>
        raw = os.path.abspath(os.path.expanduser(pos[0]))
        if os.path.basename(os.path.dirname(raw)) != "raw":
            raise SystemExit("usage: ugc new <Client>/raw/<clip>   or   ugc new <project dir> <raw video>")
        proj = os.path.join(os.path.dirname(os.path.dirname(raw)), "edits", os.path.splitext(os.path.basename(raw))[0])
    elif len(pos) == 2:
        proj, raw = os.path.abspath(os.path.expanduser(pos[0])), os.path.abspath(os.path.expanduser(pos[1]))
    else:
        raise SystemExit("usage: ugc new <Client>/raw/<clip>   or   ugc new <project dir> <raw video> [--script script.txt]")
    if not os.path.exists(raw):
        raise SystemExit(f"no such video: {raw}")
    os.makedirs(proj, exist_ok=True)
    link = os.path.join(proj, "source" + os.path.splitext(raw)[1].lower())
    if not os.path.lexists(link):
        os.symlink(raw, link)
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
    if cmd == "cleanup":
        from . import cleanup; return cleanup.main(args)
    if cmd == "today":
        from . import today; return today.main(args)
    if cmd == "doctor":
        from . import doctor; return doctor.main(args)
    if cmd == "research":
        from . import research; return research.main(args)
    if cmd == "browser":
        from . import web; return web.main(args)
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
        "verify": lambda: __import__("ugc.verify", fromlist=["x"]).verify(proj, cfg, "--fast" in rest),
    }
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
