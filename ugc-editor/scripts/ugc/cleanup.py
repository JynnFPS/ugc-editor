"""ugc cleanup [<Campaign>] [--old] [--apply] [--days N]

Shows what takes disk space under the campaigns root and which of it the editor can rebuild. Nothing is deleted
without --apply, and --apply deletes only rebuildable editor files:
  <Campaign>/edits/<video>/work/   the 30 fps rebuild of the source, the cut, caption images, composed picture
                                  (ugc all remakes them from the raw clip), for videos whose export is done
                                  (out/<name>.mp4 exists) and that weren't touched in the last N days (default 2).
With --old it also lists (and --apply then deletes) the old per-campaign scripts' in-between files inside any work/
folder: src30.mov (the 30 fps rebuild of a raw clip), cut.mov, composed.mov and *backup* videos, older than N days.
Their raw clips and finished exports stay, so they can be remade; old projects just can't be re-rendered instantly.
Never touched: raw/, broll/, assets/, references/, finished/, inbox/, out/, edit.txt, project files, anything else.
"""
import os
import shutil
import time

from . import config


def size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    t = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            try:
                t += os.lstat(os.path.join(r, f)).st_size
            except OSError:
                pass
    return t


def gb(b):
    return f"{b / 1e9:6.2f} GB"


def newest(p):
    m = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            try:
                m = max(m, os.lstat(os.path.join(r, f)).st_mtime)
            except OSError:
                pass
    return m


def rebuildable(camp, days):
    out = []
    ed = os.path.join(camp, "edits")
    if not os.path.isdir(ed):
        return out
    for v in sorted(os.listdir(ed)):
        work, o = os.path.join(ed, v, "work"), os.path.join(ed, v, "out")
        done = os.path.isdir(o) and any(f.endswith(".mp4") for f in os.listdir(o))
        if os.path.isdir(work) and done and time.time() - newest(os.path.join(ed, v)) > days * 86400:
            out.append(work)
    return out


OLD_NAMES = ("src30.mov", "cut.mov", "composed.mov")


def old_scratch(camp, days):
    out = []
    for r, ds, fs in os.walk(camp):
        ds[:] = [d for d in ds if d not in ("raw", "finished", "finished videos", "inbox", "broll", "assets", "edits")]
        if "work" not in r.split(os.sep):
            continue
        for f in fs:
            p = os.path.join(r, f)
            if (f in OLD_NAMES or ("backup" in f.lower() and f.lower().endswith((".mp4", ".mov")))) and \
                    time.time() - os.lstat(p).st_mtime > days * 86400:
                out.append(p)
    return out


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__); return
    root = config.root()
    days = float(args[args.index("--days") + 1]) if "--days" in args else 2
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--days")]
    camps = [os.path.join(root, n) for n in names] or sorted(
        os.path.join(root, d) for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not d.startswith("."))
    st = shutil.disk_usage(root)
    print(f"disk: {gb(st.free).strip()} free of {gb(st.total).strip()} ({100 * st.used // st.total}% used)\n")
    total_rb, rows = [], []
    for c in camps:
        if os.path.realpath(c) == os.path.realpath(os.path.dirname(config.EDITOR)):
            continue
        subs = sorted(((size(os.path.join(c, s)), s) for s in os.listdir(c) if not s.startswith(".")), reverse=True)
        rb = rebuildable(c, days) + (old_scratch(c, days) if "--old" in args else [])
        total_rb += rb
        rows.append((sum(b for b, _ in subs), os.path.basename(c), subs[:4], sum(size(w) for w in rb)))
    for tot, name, subs, rbs in sorted(rows, reverse=True):
        print(f"{gb(tot)}  {name}" + (f"   (rebuildable: {gb(rbs).strip()})" if rbs else ""))
        for b, s in subs:
            if b > 50e6:
                print(f"           {gb(b)}  {s}/")
    freed = sum(size(w) for w in total_rb)
    print(f"\nrebuildable: {gb(freed).strip()} in {len(total_rb)} folders/files"
          + ("" if "--old" in args else "  (add --old for the old scripts' src30/cut/backup files)"))
    if "--apply" not in args:
        print("nothing deleted. --apply deletes exactly these.")
        return
    for w in total_rb:
        shutil.rmtree(w) if os.path.isdir(w) else os.remove(w)
        print(f"   deleted {os.path.relpath(w, root)}")
    print(f"freed {gb(freed).strip()}; free now {gb(shutil.disk_usage(root).free).strip()}")
