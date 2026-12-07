"""Today's Work: one folder (default ~/Desktop/Today's Work) that always holds today's finished edits.

  ugc today                 bring the folder up to date now
  ugc today --install       keep it up to date automatically (a background job, every 2 minutes and at login)
  ugc today --uninstall     stop the background job (the folder stays)

Every campaign's finished/<today>/ (and the older finished videos/<today>/) is mirrored into
<Today's Work>/<Campaign>/. The files are hard links: real videos you can open, drag and upload, using no extra
disk space. When the day changes, yesterday's files leave the folder (the originals stay in each campaign's
finished/<date>/). Only files this command put there are ever removed; anything you add yourself stays.
Folder: [today] folder in ~/.ugc-editor/settings.toml.
"""
import datetime as dt
import json
import os
import plistlib
import shutil
import subprocess
import sys

from . import config

VIDEO = (".mp4", ".mov", ".m4v")
LABEL = "com.ugc-editor.today"
AGENT = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def folder():
    return os.path.abspath(os.path.expanduser(config._user().get("today", {}).get("folder", "~/Desktop/Today's Work")))


def sources(day):
    root = config.root()
    out = []
    if not os.path.isdir(root):
        return out
    for client in sorted(os.listdir(root)):
        for fin in ("finished", "finished videos"):
            d = os.path.join(root, client, fin, day)
            if os.path.isdir(d):
                out += [(client, os.path.join(d, f)) for f in sorted(os.listdir(d))
                        if f.lower().endswith(VIDEO) and not f.startswith(".")]
    return out


def _place(src, dst):
    """Hard link (no extra space); a copy if the folder is on another disk."""
    try:
        if os.path.exists(dst) and os.stat(dst).st_ino == os.stat(src).st_ino:
            return False
        tmp = dst + ".part"
        if os.path.lexists(tmp):
            os.remove(tmp)
        try:
            os.link(src, tmp)
        except OSError:
            shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        return True
    except FileNotFoundError:
        return False


def sync(quiet=False):
    day = dt.date.today().isoformat()
    top = folder()
    os.makedirs(top, exist_ok=True)
    man_path = os.path.join(top, ".today.json")
    try:
        man = json.load(open(man_path))
    except Exception:
        man = {"files": []}
    want, added = {}, 0
    for client, src in sources(day):
        rel = os.path.join(client, os.path.basename(src))
        want[rel] = src
        os.makedirs(os.path.join(top, client), exist_ok=True)
        added += _place(src, os.path.join(top, rel))
    removed = 0
    for rel in man.get("files", []):                       # ours, and no longer today's -> out
        if rel not in want and os.path.lexists(p := os.path.join(top, rel)):
            os.remove(p); removed += 1
    for client in os.listdir(top):                         # drop emptied campaign folders
        d = os.path.join(top, client)
        if os.path.isdir(d) and not [f for f in os.listdir(d) if f != ".DS_Store"]:
            shutil.rmtree(d, ignore_errors=True)
    json.dump({"day": day, "files": sorted(want)}, open(man_path, "w"), indent=1)
    if not quiet:
        print(f"Today's Work ({day}): {len(want)} edits from {len({c for c, _ in sources(day)})} campaigns"
              f" -> {top}  (+{added} new, -{removed} old)")
    return want


def install():
    launcher = os.path.join(config.EDITOR, "bin", "ugc")
    os.makedirs(os.path.dirname(AGENT), exist_ok=True)
    log = os.path.join(config.USER_DIR, "today.log")
    os.makedirs(config.USER_DIR, exist_ok=True)
    plistlib.dump({"Label": LABEL, "ProgramArguments": ["/bin/zsh", launcher, "today", "--quiet"],
                   "StartInterval": 120, "RunAtLoad": True, "StandardOutPath": log, "StandardErrorPath": log},
                  open(AGENT, "wb"))
    uid = str(os.getuid())
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", AGENT], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", AGENT], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"launchctl: {r.stderr.strip()}")
    print(f"Today's Work now updates itself every 2 minutes and at login ({AGENT}).")


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", AGENT], capture_output=True)
    if os.path.exists(AGENT):
        os.remove(AGENT)
    print("stopped the Today's Work background job (the folder stays).")


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__); return
    if "--install" in args:
        sync(); return install()
    if "--uninstall" in args:
        return uninstall()
    sync(quiet="--quiet" in args)
