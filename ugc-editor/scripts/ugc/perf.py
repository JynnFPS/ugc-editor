"""Performance database: what each export looked like, and how it did once posted.

  ugc perf accounts <Client> @acct [@acct2 ...]   where that campaign's videos get posted (Instagram)
  ugc perf sync [<Client>]      read each account's Reels tab (views), match posts to exports, save
  ugc perf report [<Client>] [--json]   what performs: trial winners, hooks, length, pace, music

Every render logs itself (exports table): client, hook, length, words/s, cuts, music, trial group.
`sync` reads the posting accounts' Reels tabs with the editor's browser (views show signed out;
signed out only shows the newest ~12, so sync often or sign in with `ugc browser login`),
gets likes/comments/date with yt-dlp, and matches each post to an export by length, then by
picture (trial versions have the same length, so it compares a frame from the hook).
The database is ~/.ugc-editor/performance.db (yours only, never in the repo).
"""
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import tomllib

import numpy as np

from . import config

DB = os.path.join(config.USER_DIR, "performance.db")
SCHEMA = """
create table if not exists exports(file text primary key, client text, project text, name text, date text,
  kind text, trial_group text, hook text, length real, words int, wps real, cuts int, music text, first_line text);
create table if not exists posts(url text primary key, client text, account text, posted int, views int,
  likes int, comments int, length real, caption text, export_file text, checked int);
create table if not exists views(url text, at int, views int);
"""


def db():
    os.makedirs(config.USER_DIR, exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    return c


def _client_of(proj):
    return os.path.basename(os.path.dirname(os.path.dirname(proj))) if \
        os.path.basename(os.path.dirname(proj)) == "edits" else None


def _hook(proj, cfg):
    if cfg.get("hook_title"):
        return " / ".join(cfg["hook_title"])
    if (cfg.get("fx") or {}).get("title"):
        return cfg["fx"]["title"]
    sp = os.path.join(proj, "scenes.toml")
    if os.path.exists(sp):
        t = tomllib.load(open(sp, "rb")).get("layout", {}).get("title")
        if t:
            return " / ".join(t) if isinstance(t, list) else t
    return None


def log_export(proj, cfg, out, total, clips, kind="edit", group=None, hook=None):
    words = [w for c in clips["clips"] for w in c["out_words"]]
    music = (cfg.get("audio") or {}).get("music") or ""
    fin = os.path.join(os.path.dirname(os.path.dirname(proj)), "finished",
                       datetime.date.today().isoformat(), os.path.basename(out))
    row = (fin if os.path.exists(fin) else out, _client_of(proj), proj, os.path.basename(out)[:-4],
           datetime.date.today().isoformat(), kind, group, hook or _hook(proj, cfg), round(total, 2), len(words),
           round(len(words) / total, 2) if total else 0, len(clips["clips"]), os.path.basename(music) or None,
           " ".join(w["w"] for w in words[:10]))
    with db() as c:
        c.execute("insert or replace into exports values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)


# ------------------------------------------------------------------ accounts
def _client_toml(client):
    return os.path.join(config.root(), client, "client.toml")


def accounts(client):
    p = _client_toml(client)
    if not os.path.exists(p):
        return []
    return tomllib.load(open(p, "rb")).get("posting", {}).get("instagram", [])


def set_accounts(client, accts):
    p = _client_toml(client)
    if not os.path.isdir(os.path.dirname(p)):
        raise SystemExit(f"no campaign folder {os.path.dirname(p)}")
    accts = ["@" + a.lstrip("@").strip("/").split("/")[-1] for a in accts]
    txt = open(p).read() if os.path.exists(p) else ""
    txt = re.sub(r"\n?\[posting\][^\[]*", "\n", txt).rstrip()
    txt += ("\n\n" if txt else "") + "[posting]\ninstagram = [" + ", ".join(f'"{a}"' for a in accts) + \
           "]   # where this campaign's videos get posted (ugc perf sync)\n"
    open(p, "w").write(txt)
    print(f"{client}: posting accounts {', '.join(accts)}")


def all_clients():
    root = config.root()
    return [d for d in sorted(os.listdir(root)) if accounts(d)] if os.path.isdir(root) else []


# ------------------------------------------------------------------ sync
def _num(s):
    s = (s or "").strip().replace(",", "")
    m = re.match(r"([\d.]+)\s*([KkMm]?)", s)
    if not m:
        return None
    return int(float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()])


def _reels_tab(acct, n=60):
    """[(url, views)] from an account's Reels tab."""
    from playwright.sync_api import sync_playwright
    from . import web
    web._ensure_browser()
    seen = {}
    with sync_playwright() as p:
        ctx = web.context(p)
        page = ctx.new_page()
        page.goto(f"https://www.instagram.com/{acct.lstrip('@')}/reels/", wait_until="domcontentloaded")
        page.wait_for_timeout(4500)
        for _ in range(12):
            for h, t in page.eval_on_selector_all(
                    "a[href*='/reel/']", "els => els.map(e => [e.getAttribute('href'), e.innerText])"):
                m = re.search(r"/reel/([\w-]+)", h or "")
                if m:
                    seen.setdefault(f"https://www.instagram.com/reel/{m.group(1)}/", _num(t.split("\n")[0]))
            if len(seen) >= n:
                break
            page.mouse.wheel(0, 2500); page.wait_for_timeout(1500)
        ctx.close()
    return list(seen.items())


def _ytdlp(*a):
    return subprocess.run([sys.executable, "-m", "yt_dlp", "--no-warnings", *a], capture_output=True, text=True)


def _frame(path, t, size=(54, 96)):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
                        f"scale={size[0]}:{size[1]},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    return a.astype(float) if a.size == size[0] * size[1] else None


def _length(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def _details(url, tmp):
    """likes, comments, posted, caption, length, and a downloaded copy for matching."""
    j = _ytdlp("-j", "--skip-download", url)
    d = json.loads(j.stdout.splitlines()[-1]) if j.returncode == 0 and j.stdout.strip() else {}
    f = os.path.join(tmp, re.sub(r"\W", "", url[-14:]) + ".mp4")
    _ytdlp("-f", "worst[ext=mp4]/worst", "-o", f, url)
    return dict(likes=d.get("like_count"), comments=d.get("comment_count"), posted=d.get("timestamp"),
                caption=(d.get("description") or "")[:300], length=_length(f) if os.path.exists(f) else None,
                file=f if os.path.exists(f) else None)


def _match(c, client, post):
    """The export this post is: same length (±0.15 s), made before it was posted; ties by picture."""
    if not post["length"]:
        return None
    taken = {r[0] for r in c.execute("select export_file from posts where export_file is not null")}
    rows = [r for r in c.execute("select file, date from exports where client=? and abs(length-?)<0.15",
                                 (client, post["length"])) if r[0] not in taken and os.path.exists(r[0])]
    if post["posted"]:
        day = datetime.date.fromtimestamp(post["posted"]).isoformat()
        rows = [r for r in rows if r[1] <= day] or rows
    if len(rows) <= 1 or not post["file"]:
        return rows[0][0] if rows else None
    best = None
    for f, _ in rows:                                          # trial versions differ in the hook title
        dist = 0
        for t in (0.5, 1.5):
            a, b = _frame(post["file"], t), _frame(f, t)
            dist += np.abs(a - b).mean() if a is not None and b is not None else 999
        if best is None or dist < best[0]:
            best = (dist, f)
    return best[1]


def sync(client=None):
    clients = [client] if client else all_clients()
    if not clients:
        raise SystemExit("no posting accounts yet: ugc perf accounts <Client> @account")
    c = db(); now = int(time.time())
    with tempfile.TemporaryDirectory() as tmp:
        for cl in clients:
            for acct in accounts(cl):
                tab = _reels_tab(acct)
                print(f"{cl} {acct}: {len(tab)} reels on the Reels tab")
                new = 0
                for url, views in tab:
                    old = c.execute("select export_file, length from posts where url=?", (url,)).fetchone()
                    if views is not None:
                        c.execute("insert into views values (?,?,?)", (url, now, views))
                    if old:
                        c.execute("update posts set views=coalesce(?, views), checked=? where url=?", (views, now, url))
                        if old[0]:
                            continue
                    d = _details(url, tmp)
                    exp = _match(c, cl, d)
                    c.execute("insert or replace into posts values (?,?,?,?,?,?,?,?,?,?,?)",
                              (url, cl, acct, d["posted"], views, d["likes"], d["comments"], d["length"],
                               d["caption"], exp, now))
                    new += 1
                    if d["file"]:
                        os.remove(d["file"])
                c.commit()
                matched = c.execute("select count(*) from posts where account=? and export_file is not null",
                                    (acct,)).fetchone()[0]
                print(f"   {new} new, {matched} matched to an edit")
    c.close()


# ------------------------------------------------------------------ report
def _med(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if xs else None


def _hook_kind(h):
    h = (h or "").lower()
    if not h:
        return "no title"
    if h.startswith("pov"):
        return "POV"
    if "?" in h:
        return "question"
    if re.search(r"\d", h):
        return "number"
    if re.search(r"\b(me|my|i)\b", h):
        return "personal"
    return "statement"


def report(client=None, as_json=False):
    c = db()
    q = ("select p.url, p.client, p.views, p.likes, p.comments, p.posted, e.file, e.kind, e.trial_group, e.hook, "
         "e.length, e.wps, e.cuts, e.music from posts p join exports e on e.file = p.export_file")
    rows = [dict(zip(["url", "client", "views", "likes", "comments", "posted", "file", "kind", "group", "hook",
                      "length", "wps", "cuts", "music"], r))
            for r in c.execute(q + (" where p.client=?" if client else ""), (client,) if client else ())]
    unmatched = c.execute("select count(*) from posts where export_file is null" +
                          (" and client=?" if client else ""), (client,) if client else ()).fetchone()[0]
    c.close()
    out = {"videos": len(rows), "unmatched_posts": unmatched, "trials": {}, "by": {}}
    for r in rows:
        if r["group"]:
            out["trials"].setdefault(r["group"], []).append({"hook": r["hook"], "views": r["views"], "url": r["url"]})
    for g in out["trials"].values():
        g.sort(key=lambda x: -(x["views"] or 0))

    def bucket(name, f):
        b = {}
        for r in rows:
            b.setdefault(f(r), []).append(r["views"])
        out["by"][name] = {k: {"videos": len(v), "median_views": _med(v)} for k, v in sorted(b.items(), key=str)}

    bucket("hook type", lambda r: _hook_kind(r["hook"]))
    bucket("length", lambda r: "<20 s" if r["length"] < 20 else "20-30 s" if r["length"] < 30 else
           "30-45 s" if r["length"] < 45 else "45 s+")
    bucket("pace", lambda r: "<2.8 words/s" if r["wps"] < 2.8 else "2.8-3.4 words/s" if r["wps"] < 3.4 else "3.4+ words/s")
    bucket("music", lambda r: r["music"] or "none")
    out["top"] = sorted(rows, key=lambda r: -(r["views"] or 0))[:5]
    out["bottom"] = sorted(rows, key=lambda r: (r["views"] or 0))[:5]
    if as_json:
        print(json.dumps(out, indent=1, default=str)); return out
    print(f"{out['videos']} posted videos matched to edits" + (f" ({client})" if client else "") +
          (f"; {unmatched} posts not matched" if unmatched else ""))
    if not rows:
        print("nothing to compare yet: ugc perf sync after posting"); return out
    for g, vs in out["trials"].items():
        print(f"\ntrial {g}:")
        for i, v in enumerate(vs):
            print(f"  {'WIN ' if i == 0 else '    '}{(v['views'] or 0):>9,}  {v['hook']}")
    for name, b in out["by"].items():
        print(f"\nby {name}:")
        for k, v in b.items():
            print(f"  {k:<22} {v['videos']:>3} videos   median {(v['median_views'] or 0):>9,} views")
    print("\ntop:")
    for r in out["top"]:
        print(f"  {(r['views'] or 0):>9,}  {r['length']:.0f}s  {r['hook'] or '(no title)'}  {r['url']}")
    return out


def main(args):
    if not args or args[0] not in ("accounts", "sync", "report"):
        raise SystemExit(__doc__)
    if args[0] == "accounts":
        if len(args) < 2:
            raise SystemExit("usage: ugc perf accounts <Client> @account [...]")
        if len(args) == 2:
            print(f"{args[1]}: {', '.join(accounts(args[1])) or 'no posting accounts'}"); return
        return set_accounts(args[1], args[2:])
    rest = [a for a in args[1:] if not a.startswith("--")]
    if args[0] == "sync":
        return sync(rest[0] if rest else None)
    return report(rest[0] if rest else None, "--json" in args)
