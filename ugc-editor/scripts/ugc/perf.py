"""Performance database: what each export looked like, and how it did once posted.

  ugc perf accounts <Client | me> [instagram|tiktok] @acct [@acct2 ...]   where that campaign (or you) posts
  ugc perf sync [<Client>]      read each account's posts (views ...), match posts to exports, save
  ugc perf report [<Client>] [--json]   what performs: trial winners, hooks, length, pace, music, platform
  ugc perf backfill             log finished videos already on disk (from before the database), once
  ugc perf log <file.mp4> [--client C] [--hook "a / b"] [--group G] [--music M] [--kind trial]
                                log a video made outside `ugc render` (custom scripts), so posts match it
  ugc perf auto [daily HH:MM | off | status]   sync by itself every day (a macOS launchd job), or stop

Every render logs itself (exports table): client, hook, length, words/s, cuts, music, trial group.
`sync` reads Instagram Reels tabs with the editor's browser (views show signed out, but only the
newest ~12, so sync often or sign in with `ugc browser login`) and TikTok accounts with yt-dlp
(views, likes, comments, shares, saves; no sign-in), and matches each post to an export by length,
then by picture (trial versions have the same length, so it compares frames from the hook).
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
NEW_COLS = [("posts", "platform", "text"), ("posts", "shares", "int"), ("posts", "saves", "int")]
PLATFORMS = ("instagram", "tiktok")


def db():
    os.makedirs(config.USER_DIR, exist_ok=True)
    c = sqlite3.connect(DB, timeout=60)                      # another run (a sync) may be writing
    c.executescript(SCHEMA)
    for t, col, typ in NEW_COLS:                               # older databases
        if col not in [r[1] for r in c.execute(f"pragma table_info({t})")]:
            c.execute(f"alter table {t} add column {col} {typ}")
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


def log_file(f, client=None, hook=None, group=None, music=None, kind="edit"):
    """Log a finished video made outside `ugc render`, with its hook, music and trial group.
    Keeps what was logged before for anything not given."""
    f = os.path.abspath(f)
    ln = _length(f)
    if not ln:
        raise SystemExit(f"can't read {f}")
    with db() as c:
        old = c.execute("select client, hook, trial_group, music, kind from exports where file=?", (f,)).fetchone()
        o = dict(zip(["client", "hook", "group", "music", "kind"], old or [None] * 5))
        c.execute("insert or replace into exports (file, client, project, name, date, kind, trial_group, hook, length, "
                  "music) values (?,?,?,?,?,?,?,?,?,?)",
                  (f, client or o["client"], None, os.path.splitext(os.path.basename(f))[0], dt_date(f),
                   kind if kind != "edit" or not o["kind"] else o["kind"], group or o["group"], hook or o["hook"],
                   round(ln, 2), music or o["music"]))
    print(f"logged {os.path.basename(f)}: {round(ln, 2)} s, hook {hook or o['hook']!r}, group {group or o['group']}, "
          f"music {music or o['music']}  (unmatched posts are matched again at the next sync)")


# ------------------------------------------------------------------ accounts
ME = "me"                                                      # your own accounts: [posting] in settings.toml


def _client_toml(client):
    return config.SETTINGS if client == ME else os.path.join(config.root(), client, "client.toml")


def accounts(client, platform=None):
    """[(platform, @acct)] for a campaign (or one platform's)."""
    p = _client_toml(client)
    if not os.path.exists(p):
        return []
    P = tomllib.load(open(p, "rb")).get("posting", {})
    return [(pl, a) for pl in PLATFORMS if platform in (None, pl) for a in P.get(pl, [])]


def set_accounts(client, platform, accts):
    p = _client_toml(client)
    if client != ME and not os.path.isdir(os.path.dirname(p)):
        raise SystemExit(f"no campaign folder {os.path.dirname(p)}")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    accts = ["@" + a.lstrip("@").strip("/").split("/")[-1].lstrip("@") for a in accts]
    keep = {pl: [a for x, a in accounts(client) if x == pl] for pl in PLATFORMS}
    keep[platform] = accts
    txt = open(p).read() if os.path.exists(p) else ""
    txt = re.sub(r"^\[posting\].*?(?=^\[[A-Za-z]|\Z)", "", txt, flags=re.S | re.M).rstrip()
    txt += ("\n\n" if txt else "") + "[posting]                # where this campaign's videos get posted (ugc perf sync)\n"
    for pl in PLATFORMS:
        if keep[pl]:
            txt += f"{pl} = [" + ", ".join(f'"{a}"' for a in keep[pl]) + "]\n"
    open(p, "w").write(txt)
    print(f"{client}: " + "; ".join(f"{pl} {', '.join(keep[pl])}" for pl in PLATFORMS if keep[pl]))


def all_clients():
    root = config.root()
    cl = [d for d in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, d)) and accounts(d)] \
        if os.path.isdir(root) else []
    return cl + ([ME] if accounts(ME) else [])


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


def _tiktok(acct, n=60):
    """[(url, stats)] for an account's newest videos, from yt-dlp (no sign-in needed)."""
    r = _ytdlp("--flat-playlist", "-j", "--playlist-end", str(n), f"https://www.tiktok.com/{acct}")
    out = []
    for ln in r.stdout.splitlines():
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        url = f"https://www.tiktok.com/{acct}/video/{d['id']}"
        out.append((url, dict(views=d.get("view_count"), likes=d.get("like_count"), comments=d.get("comment_count"),
                              shares=d.get("repost_count"), saves=d.get("save_count"), posted=d.get("timestamp"),
                              caption=(d.get("description") or "")[:300], length=d.get("duration"),
                              sound=f"{d.get('artist') or ''} - {d['track']}" if d.get("track") else None)))
    if not out:
        print(f"   tiktok {acct}: nothing listed ({(r.stderr or '').strip().splitlines()[-1:] or 'no output'})")
    return out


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


def _match(c, client, post, tol=0.15, url=None):
    """The export this post is: same length (±tol s; TikTok gives whole seconds), made before it was posted;
    ties by picture. Each export matches one post per platform."""
    if not post["length"]:
        return None
    taken = {r[0] for r in c.execute("select export_file from posts where export_file is not null and platform=? "
                                     "and url<>?", (post.get("platform"), url or ""))}
    q = "select file, date from exports where abs(length-?)<?" + ("" if client == ME else " and client=?")
    rows = [r for r in c.execute(q, (post["length"], tol) + (() if client == ME else (client,)))
            if r[0] not in taken and os.path.exists(r[0])]
    if post.get("posted"):
        day = datetime.date.fromtimestamp(post["posted"]).isoformat()
        rows = [r for r in rows if r[1] <= day] or rows
    if len(rows) == 1 and tol < 0.5 or not rows:
        return rows[0][0] if rows else None
    if not post.get("file"):
        return rows[0][0] if len(rows) == 1 else None
    best = None
    for f, _ in rows:                                          # trial versions differ in the hook title
        dist = 0
        for t in (0.5, 1.5):
            a, b = _frame(post["file"], t), _frame(f, t)
            dist += np.abs(a - b).mean() if a is not None and b is not None else 999
        if best is None or dist < best[0]:
            best = (dist, f)
    return best[1] if best[0] < 40 else None                    # nothing looks like it


def _save(c, url, cl, pl, acct, d, exp, now):
    c.execute("insert or replace into posts (url, client, account, posted, views, likes, comments, length, caption, "
              "export_file, checked, platform, shares, saves) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (url, cl, acct, d.get("posted"), d.get("views"), d.get("likes"), d.get("comments"), d.get("length"),
               d.get("caption"), exp, now, pl, d.get("shares"), d.get("saves")))


def sync(client=None):
    clients = [client] if client else all_clients()
    if not clients:
        raise SystemExit("no posting accounts yet: ugc perf accounts <Client> instagram|tiktok @account")
    c = db(); now = int(time.time())
    with tempfile.TemporaryDirectory() as tmp:
        for cl in clients:
            for pl, acct in accounts(cl):
                new = 0
                if pl == "instagram":
                    tab = _reels_tab(acct)
                    print(f"{cl} instagram {acct}: {len(tab)} reels on the Reels tab")
                    for url, views in tab:
                        old = c.execute("select export_file from posts where url=?", (url,)).fetchone()
                        if views is not None:
                            c.execute("insert into views values (?,?,?)", (url, now, views))
                        if old:
                            c.execute("update posts set views=coalesce(?, views), checked=? where url=?", (views, now, url))
                            if old[0]:
                                continue
                        d = _details(url, tmp); d["views"] = views; d["platform"] = pl
                        _save(c, url, cl, pl, acct, d, _match(c, cl, d, url=url), now); new += 1
                        if d["file"]:
                            os.remove(d["file"])
                else:
                    vids = _tiktok(acct)
                    print(f"{cl} tiktok {acct}: {len(vids)} videos")
                    for url, d in vids:
                        d["platform"] = pl
                        if d.get("views") is not None:
                            c.execute("insert into views values (?,?,?)", (url, now, d["views"]))
                        old = c.execute("select export_file from posts where url=?", (url,)).fetchone()
                        exp = old[0] if old and old[0] else None
                        if not exp:
                            cand = c.execute("select count(*) from exports where abs(length-?)<1.0" +
                                             ("" if cl == ME else " and client=?"),
                                             (d["length"] or -9,) + (() if cl == ME else (cl,))).fetchone()[0]
                            if cand:                           # download only when an export could be it
                                f = os.path.join(tmp, url.rsplit("/", 1)[-1] + ".mp4")
                                _ytdlp("-f", "worst[ext=mp4]/worst", "-o", f, url)
                                d["file"] = f if os.path.exists(f) else None
                                if d["file"]:
                                    d["length"] = _length(f) or d["length"]
                                exp = _match(c, cl, d, tol=1.0, url=url)
                                if d.get("file"):
                                    os.remove(d["file"])
                            new += not old
                        _save(c, url, cl, pl, acct, d, exp, now)
                c.commit()
                matched = c.execute("select count(*) from posts where account=? and platform=? and export_file is not null",
                                    (acct, pl)).fetchone()[0]
                print(f"   {new} new, {matched} matched to an edit")
    c.close()
    open(os.path.join(config.USER_DIR, "perf-last-sync"), "w").write(datetime.datetime.now().isoformat(timespec="minutes"))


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
         "e.length, e.wps, e.cuts, e.music, p.platform, p.shares, p.saves "
         "from posts p join exports e on e.file = p.export_file")
    rows = [dict(zip(["url", "client", "views", "likes", "comments", "posted", "file", "kind", "group", "hook",
                      "length", "wps", "cuts", "music", "platform", "shares", "saves"], r))
            for r in c.execute(q + (" where p.client=?" if client else ""), (client,) if client else ())]
    unmatched = c.execute("select count(*) from posts where export_file is null" +
                          (" and client=?" if client else ""), (client,) if client else ()).fetchone()[0]
    c.close()
    out = {"videos": len(rows), "unmatched_posts": unmatched, "trials": {}, "by": {}}
    for r in rows:
        if r["group"]:
            out["trials"].setdefault(f'{r["group"]} ({r["platform"] or "instagram"})', []).append(
                {"hook": r["hook"], "views": r["views"], "url": r["url"]})
    for g in out["trials"].values():
        g.sort(key=lambda x: -(x["views"] or 0))

    def bucket(name, f):
        b = {}
        for r in rows:
            b.setdefault(f(r), []).append(r["views"])
        out["by"][name] = {k: {"videos": len(v), "median_views": _med(v)} for k, v in sorted(b.items(), key=str)}

    bucket("platform", lambda r: r["platform"] or "instagram")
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
        print(f"  {(r['views'] or 0):>9,}  {r['platform'] or 'instagram':<9} {r['length']:.0f}s  "
              f"{r['hook'] or '(no title)'}  {r['url']}")
    return out


def backfill():
    """Log finished videos already on disk (made before the database existed) so posts can match them."""
    import glob
    root = config.root(); c = db(); n = 0
    have = {r[0] for r in c.execute("select file from exports")}
    for camp in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        for f in glob.glob(os.path.join(root, camp, "finished*", "**", "*.mp4"), recursive=True) + \
                glob.glob(os.path.join(root, camp, "finished videos", "**", "*.mov"), recursive=True):
            f = os.path.abspath(f)
            if f in have or "_preview" in f:
                continue
            ln = _length(f)
            if not ln:
                continue
            day = dt_date(f)
            c.execute("insert or ignore into exports (file, client, project, name, date, kind, length) values (?,?,?,?,?,?,?)",
                      (f, camp, None, os.path.splitext(os.path.basename(f))[0], day, "edit", round(ln, 2)))
            n += 1
    c.commit(); c.close()
    print(f"backfill: {n} finished videos logged")


def dt_date(f):
    m = re.search(r"(\d{4}-\d{2}-\d{2})", f)
    return m.group(1) if m else datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat()


LABEL = "com.ugc-editor.perf-sync"
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def auto(args):
    """Daily automatic sync (launchd), or off/status. The person chooses; /performance asks."""
    what = args[0] if args else "status"
    if what == "status":
        on = os.path.exists(PLIST)
        last = open(os.path.join(config.USER_DIR, "perf-last-sync")).read() if \
            os.path.exists(os.path.join(config.USER_DIR, "perf-last-sync")) else "never"
        print(f"automatic sync: {'on' if on else 'off'}; last sync {last}")
        return on
    if what == "off":
        subprocess.run(["launchctl", "unload", PLIST], capture_output=True)
        if os.path.exists(PLIST):
            os.remove(PLIST)
        print("automatic sync off: run /performance (ugc perf sync) whenever you want numbers")
        return
    if what != "daily":
        raise SystemExit("usage: ugc perf auto daily [HH:MM] | off | status")
    hh, mm = (args[1] if len(args) > 1 else "10:00").split(":")
    ugc = os.path.join(config.EDITOR, "bin", "ugc")
    log = os.path.join(config.USER_DIR, "perf-sync.log")
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    open(PLIST, "w").write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>/bin/zsh</string><string>-lc</string>
    <string>'{ugc}' perf sync</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>{int(hh)}</integer>
    <key>Minute</key><integer>{int(mm)}</integer></dict>
  <key>StandardOutPath</key><string>{log}</string><key>StandardErrorPath</key><string>{log}</string>
</dict></plist>
""")
    subprocess.run(["launchctl", "unload", PLIST], capture_output=True)
    r = subprocess.run(["launchctl", "load", PLIST], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"couldn't turn on automatic sync: {r.stderr.strip()}")
    print(f"automatic sync on: every day at {int(hh):02d}:{int(mm):02d} (if the Mac is asleep, it runs when it wakes); "
          f"log {log}. Turn off: ugc perf auto off")


def main(args):
    if args and args[0] == "backfill":
        return backfill()
    if args and args[0] == "log":
        if len(args) < 2:
            raise SystemExit("usage: ugc perf log <file.mp4> [--client C] [--hook ...] [--group G] [--music M] [--kind K]")
        opt = lambda k: args[args.index(k) + 1] if k in args else None
        return log_file(args[1], opt("--client"), opt("--hook"), opt("--group"), opt("--music"), opt("--kind") or "edit")
    if not args or args[0] not in ("accounts", "sync", "report", "auto"):
        raise SystemExit(__doc__)
    if args[0] == "auto":
        return auto(args[1:])
    if args[0] == "accounts":
        if len(args) < 2:
            raise SystemExit("usage: ugc perf accounts <Client> [instagram|tiktok] @account [...]")
        if len(args) == 2:
            acc = accounts(args[1])
            print(f"{args[1]}: " + ("; ".join(f"{pl} {a}" for pl, a in acc) or "no posting accounts")); return
        pl, rest = (args[2], args[3:]) if args[2] in PLATFORMS else ("instagram", args[2:])
        if not rest:
            raise SystemExit("give at least one @account")
        return set_accounts(args[1], pl, rest)
    rest = [a for a in args[1:] if not a.startswith("--")]
    if args[0] == "sync":
        return sync(rest[0] if rest else None)
    return report(rest[0] if rest else None, "--json" in args)
