"""ugc doctor: is everything installed and linked? Prints one line per check; --json for /setup.

Checks ffmpeg (with libx264), the Python env, the skill and slash-command links, settings.toml,
the client folders under the root, and which sites the editor browser is signed in to (no sign-in is required).
"""
import glob
import json
import os
import sys

from . import config, media

REPO = os.path.dirname(config.EDITOR)
LAYOUT = ["inbox", "raw", "broll", "assets", "references", "edits", "finished"]


def _link_ok(link, target):
    return os.path.islink(link) and os.path.realpath(link) == os.path.realpath(target)


def checks():
    r = {}
    ff = os.path.exists(media.FF) and "libx264" in media.run([media.FF, "-hide_banner", "-encoders"]).stdout
    r["ffmpeg"] = (ff, media.FF if ff else "brew install ffmpeg")
    env = os.path.exists(os.path.join(REPO, ".venv", "bin", "python"))
    r["python env"] = (env, os.path.join(REPO, ".venv") if env else f"cd {REPO} && uv sync")
    sk = os.path.expanduser("~/.claude/skills/ugc-editor")
    r["skill link"] = (_link_ok(sk, config.EDITOR), sk if _link_ok(sk, config.EDITOR) else f"ln -s {config.EDITOR} {sk}")
    cmds = sorted(glob.glob(os.path.join(REPO, "commands", "*.md")))
    missing = [os.path.basename(c) for c in cmds
               if not _link_ok(os.path.expanduser(f"~/.claude/commands/{os.path.basename(c)}"), c)]
    r["slash commands"] = (not missing, "missing: " + ", ".join(missing) if missing else
                           " ".join("/" + os.path.basename(c)[:-3] for c in cmds))
    r["settings.toml"] = (os.path.exists(config.SETTINGS), config.SETTINGS if os.path.exists(config.SETTINGS) else "run /setup")
    root = config.root()
    dirs = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not d.startswith(".")
                  and os.path.realpath(os.path.join(root, d)) != os.path.realpath(REPO)) if os.path.isdir(root) else []
    clients = [d for d in dirs if sum(os.path.isdir(os.path.join(root, d, s)) for s in LAYOUT) >= 4]
    r["client root"] = (os.path.isdir(root), root)
    r["clients"] = (True, ", ".join(clients) or "none yet (ugc client <Name>)")
    r["other folders"] = (True, ", ".join(d for d in dirs if d not in clients) or "none")
    signed = []
    if os.path.isdir(os.path.join(config.USER_DIR, "browser")):
        try:
            from playwright.sync_api import sync_playwright
            from . import web
            with sync_playwright() as p:
                ctx = web.context(p)
                names = {(c["domain"], c["name"]) for c in ctx.cookies()}
                ctx.close()
            if any("instagram" in d and n == "sessionid" for d, n in names):
                signed.append("instagram")
            if any("pinterest" in d and n == "_pinterest_sess" for d, n in names):
                signed.append("pinterest")
        except Exception:
            pass
    r["signed in (optional)"] = (True, ", ".join(signed) or "nothing (not needed)")
    return r


def main(args):
    r = checks()
    if "--json" in args:
        print(json.dumps({k: {"ok": ok, "info": info} for k, (ok, info) in r.items()}, indent=1)); return
    for k, (ok, info) in r.items():
        print(f"{'ok ' if ok else 'NO '} {k:22} {info}")
    if not all(ok for ok, _ in r.values()):
        sys.exit(1)
