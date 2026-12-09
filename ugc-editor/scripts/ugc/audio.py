"""Music library: trending songs + your own audio, and a picker that fits a track to an edit.

  ugc audio trending [--n 200] [--no-download]   refresh the trending list and download what's missing
  ugc audio add <file | Instagram reel link | YouTube link> [--name "Title - Artist"]   add your own
  ugc audio list [--own | --trending] [--find text]
  ugc audio rising [-n 15] [--holiday]           what's rising or new on TikTok right now
  ugc audio pick <project> [--own] [--holiday] [--apply]   best track for this edit (beats on its cuts, trending, not
                                                 used lately by the campaign; holiday songs only with --holiday); --apply writes it
  ugc audio remove <id>

Trending list (refresh with `trending`, ideally daily: momentum comes from comparing snapshots): Tokchart's free
TikTok charts (top 10 songs and sounds, worldwide and in 6 countries: rank and rank change; its paid columns are
not read) and its genre charts (videos made a day). Each track gets a momentum: new, rising, steady or fading,
from today's rank moves and how its spread, rank and daily videos changed since a snapshot 3-10 days ago.
Fading tracks are never picked. Songs used by outlier videos in your niches (`ugc hooks scan`) get a boost.
The Spotify US daily chart (kworb.net) fills up to --n, marked "chart": popular, but not a TikTok trend.
Audio comes from YouTube (yt-dlp, "<artist> - <title> official audio"). Files and library.json live in
~/.ugc-editor/audio/ (yours only, never in the repo). Your own audio is never removed by a refresh;
trending tracks that drop off the list stay until `ugc cleanup` asks (they're marked, not deleted).

Music burned into a post can get it muted or limited on Instagram/TikTok; that's the trade-off of
mixing it in. Library tracks are set [audio] library_below LU under the edit's voice (default 16).
"""
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.request

from . import config

DIR = os.path.join(config.USER_DIR, "audio")
LIB = os.path.join(DIR, "library.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
TOK = ["united-states", "uk", "canada", "australia"]
HOLIDAY = re.compile(r"christmas|xmas|jingle|santa|holiday|snow|sleigh|navidad|feliz|mistletoe|wonderful time|holly|rudolph|reindeer|winter wonderland|silent night|deck the|frosty|carol|noel|last christmas|the tree|merry", re.I)


def load():
    return json.load(open(LIB)) if os.path.exists(LIB) else {"tracks": []}


def save(lib):
    os.makedirs(DIR, exist_ok=True)
    json.dump(lib, open(LIB + ".tmp", "w"), indent=1, ensure_ascii=False)
    os.replace(LIB + ".tmp", LIB)


def _id(artist, title):
    return re.sub(r"[^a-z0-9]+", "-", f"{artist} {title}".lower()).strip("-")[:80]


def _get(url):
    import time
    time.sleep(1.5)                                            # be gentle with the chart sites
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


# ------------------------------------------------------------------ trending lists
COUNTRIES = ["", "united-states", "uk", "canada", "australia", "philippines", "nigeria"]   # "" = worldwide
ENGLISH = {"", "united-states", "uk", "canada", "australia"}     # markets whose songs go in the library


def _move(r):
    """Tokchart's rank change (its title: "Up 20", "Down 6", "Same place", "New"): 'new', +n, -n or 0."""
    m = re.search(r'class="ch-mv[^"]*"[^>]*title="([^"]*)"', r)
    if not m:
        return None
    t = m.group(1).lower()
    if "new" in t or "entry" in t:
        return "new"
    n = re.search(r"(\d+)", t)
    return 0 if not n else int(n.group(1)) * (1 if t.startswith("up") else -1)


def _tokchart(kind, country):
    """[{rank, move, artist, title, genre}] from a Tokchart page's free top 10 (rank and rank change only:
    its videos-per-day and growth columns are paid, so they are not read)."""
    t = _get(f"https://tokchart.com/tiktok-trending-{kind}" + (f"/{country}" if country else ""))
    out = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        rk, ti = re.search(r'ch-rkn">(\d+)', r), re.search(r'ui-t[^"]*">([^<]+)<', r)
        if rk and ti:
            a, g = re.search(r'ui-a[^"]*">([^<]*)<', r), re.search(r'ch-genre">([^<]*)<', r)
            out.append(dict(rank=int(rk.group(1)), move=_move(r), title=html.unescape(ti.group(1).strip()),
                            artist=html.unescape(a.group(1).strip()).replace(" Official", "") if a else "",
                            genre=html.unescape(g.group(1).strip()) if g else ""))
    if not out:                                                # other layouts: the page's ItemList
        for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
            try:
                d = json.loads(blob)
            except ValueError:
                continue
            me = d.get("mainEntity") if isinstance(d, dict) else None
            for me in (me if isinstance(me, list) else [me]):
                if not isinstance(me, dict) or me.get("@type") != "ItemList":
                    continue
                for i, it in enumerate(me.get("itemListElement", []), 1):
                    rec = it.get("item") if isinstance(it.get("item"), dict) else {}
                    by = rec.get("byArtist") or []
                    by = [by] if isinstance(by, dict) else by
                    if rec.get("name"):
                        out.append(dict(rank=i, move=None, title=html.unescape(rec["name"]), genre=rec.get("genre", ""),
                                        artist=html.unescape(", ".join(b.get("name", "") for b in by if isinstance(b, dict)))
                                        .replace(" Official", "")))
    return out


def _genres():
    """Tokchart's genre charts (free): the top songs per genre with videos made a day."""
    t = _get("https://tokchart.com/genre-charts")
    out = []
    for ti, a, pd in re.findall(r'class="mk-t"[^>]*>([^<]+)</a>\s*<div class="mk-a">([^<]*)</div>\s*'
                                r'<div class="mk-r"><b>([\d,]+)', t):
        out.append(dict(title=html.unescape(ti.strip()), artist=html.unescape(a.strip()), per_day=int(pd.replace(",", ""))))
    return out


def _kworb(n=200):
    t = _get("https://kworb.net/spotify/country/us_daily.html")
    out = []
    for a, b in re.findall(r'<a href="../artist/[^"]+">(.*?)</a> - <a href="../track/[^"]+">(.*?)</a>', t):
        out.append((html.unescape(a), html.unescape(re.sub(r"<[^>]+>", "", b)), ""))
    return out[:n]


def trending_list(n=200, spotify=True):
    """Today's TikTok charts in 12 markets + genre charts -> one row per track with its spread and moves.
    Spotify's US daily chart fills up to n (marked: popular, but not a TikTok trend)."""
    rows = {}
    def row(a, t, g=""):
        k = _id(a, t)
        return rows.setdefault(k, dict(id=k, artist=a, title=t, genre=g, countries=[], best=99, moves={},
                                       per_day=None, tiktok=True, source=""))
    for kind in ("songs", "sounds"):
        for c in COUNTRIES:
            try:
                got = _tokchart(kind, c)
            except Exception as e:
                print(f"   tokchart {kind}/{c or 'worldwide'}: {e}"); continue
            for r in got:
                if "original sound" in r["title"].lower() or "original audio" in r["title"].lower():
                    continue
                k = _id(r["artist"], r["title"])
                if c not in ENGLISH and k not in rows:
                    continue                                   # other markets only add spread to songs we keep
                x = row(r["artist"], r["title"], r["genre"])
                x["countries"].append(c or "worldwide"); x["best"] = min(x["best"], r["rank"])
                if r["move"] is not None:
                    x["moves"][c or "worldwide"] = r["move"]
                x["source"] = x["source"] or f"TikTok {kind} {c or 'worldwide'} #{r['rank']}"
    try:
        for r in _genres():
            x = row(r["artist"], r["title"]); x["per_day"] = max(x["per_day"] or 0, r["per_day"])
            x["source"] = x["source"] or "TikTok genre chart"
    except Exception as e:
        print(f"   tokchart genres: {e}")
    out = sorted(rows.values(), key=lambda x: (-len(x["countries"]), x["best"]))
    if spotify:
        try:
            for i, (a, t, g) in enumerate(_kworb(400), 1):
                k = _id(a, t)
                if k not in rows and len(out) < n:
                    rows[k] = 1
                    out.append(dict(id=k, artist=a, title=t, genre=g, countries=[], best=99, moves={}, per_day=None,
                                    tiktok=False, source=f"Spotify US daily #{i}"))
        except Exception as e:
            print(f"   kworb: {e}")
    return out[:n]


def momentum(t):
    """new / rising / steady / fading, from today's rank moves and the change since a snapshot 3-10 days ago."""
    if not t.get("tiktok", True) or not t.get("history"):
        return "chart" if not t.get("own") else "own"
    h = t["history"]; days = sorted(h)
    cur = h[days[-1]]
    old = [d for d in days[:-1] if 3 <= (datetime.date.fromisoformat(days[-1]) - datetime.date.fromisoformat(d)).days <= 10]
    sig = cur.get("up", 0) - cur.get("down", 0)
    if old:
        prev = h[old[-1]]
        sig += cur["countries"] - prev["countries"]
        sig += (prev["best"] > cur["best"]) - (prev["best"] < cur["best"])
        if cur.get("per_day") and prev.get("per_day"):
            r = cur["per_day"] / prev["per_day"]
            sig += 2 if r > 1.15 else -2 if r < 0.85 else 0
    first = (datetime.date.fromisoformat(days[-1]) - datetime.date.fromisoformat(t.get("added", days[0]))).days
    if sig <= -2:
        return "fading"
    if cur.get("new") or (first <= 3 and len(days) > 1):
        return "new"
    return "rising" if sig >= 1 else "steady"


# ------------------------------------------------------------------ files
def _ytdlp(*a):
    return subprocess.run([sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist", *a],
                          capture_output=True, text=True)


def _probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 1)
    except ValueError:
        return None


def _bpm(path):
    try:
        from . import beats
        return round(beats.beats(path)[1])
    except Exception:
        return None


def _download(src, tid):
    os.makedirs(DIR, exist_ok=True)
    out = os.path.join(DIR, tid + ".%(ext)s")
    r = _ytdlp("-f", "bestaudio", "-x", "--audio-format", "m4a", "--match-filter", "duration < 600",
               "-o", out, src)
    f = os.path.join(DIR, tid + ".m4a")
    return f if os.path.exists(f) else None


def _fetch(t):
    title = re.sub(r" - (Remaster|Single|Edited|\d{4}|Live|Radio).*$", "", t["title"], flags=re.I)
    q = f"ytsearch1:{t['artist']} - {title} official audio" if t["artist"] else f"ytsearch1:{title} audio"
    f = _download(q, t["id"])
    if f:
        t.update(file=f, length=_probe(f), bpm=_bpm(f), lufs=_lufs(f))
    return f


def trending(n=200, download=True):
    lib = load(); have = {t["id"]: t for t in lib["tracks"]}
    today = datetime.date.today().isoformat()
    for t in lib["tracks"]:
        if not t.get("own"):
            t["trending"] = False
    rows = trending_list(n)
    for rank, r in enumerate(rows, 1):
        t = have.get(r["id"])
        if not t:
            t = dict(id=r["id"], artist=r["artist"], title=r["title"], own=False, added=today, used=[])
            lib["tracks"].append(t); have[r["id"]] = t
        t.update(source=r["source"], rank=rank, trending=True, seen=today, tiktok=r["tiktok"],
                 countries=r["countries"], genre=r.get("genre") or t.get("genre", ""))
        if r["tiktok"]:
            mv = list(r["moves"].values())
            h = t.setdefault("history", {})
            h[today] = dict(countries=len(r["countries"]), best=r["best"], per_day=r["per_day"],
                            up=sum(1 for m in mv if isinstance(m, int) and m > 0),
                            down=sum(1 for m in mv if isinstance(m, int) and m < 0), new=sum(1 for m in mv if m == "new"))
            for d in sorted(h)[:-30]:
                del h[d]
    lib["refreshed"] = today
    for t in lib["tracks"]:
        t["momentum"] = momentum(t) if t.get("trending") else ("own" if t.get("own") else "off chart")
    save(lib)
    tally = {}
    for t in lib["tracks"]:
        if t.get("trending"):
            tally[t["momentum"]] = tally.get(t["momentum"], 0) + 1
    print(f"trending list: {len(rows)} tracks: " + ", ".join(f"{v} {k}" for k, v in sorted(tally.items())) +
          " (chart = Spotify fill, not a TikTok trend; fading ones are never picked)")
    if download:
        todo = [t for t in lib["tracks"] if t.get("trending") and not (t.get("file") and os.path.exists(t["file"]))]
        print(f"downloading {len(todo)} missing tracks (YouTube audio)...")
        for i, t in enumerate(todo, 1):
            ok = _fetch(t)
            print(f"   {i}/{len(todo)} {'ok ' if ok else 'NO '} {t['artist']} - {t['title']}")
            if i % 10 == 0:
                save(lib)
        save(lib)
    n_files = sum(1 for t in lib["tracks"] if t.get("file") and os.path.exists(t["file"]))
    print(f"library: {len(lib['tracks'])} tracks, {n_files} with audio, in {DIR}")


def add(src, name=None):
    lib = load()
    title, artist = name.split(" - ", 1) if name and " - " in name else (name or "", "")
    if os.path.exists(os.path.expanduser(src)):
        src = os.path.abspath(os.path.expanduser(src))
        title = title or os.path.splitext(os.path.basename(src))[0]
        tid = _id("own", title)
        os.makedirs(DIR, exist_ok=True)
        f = os.path.join(DIR, tid + ".m4a")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-c:a", "aac", "-b:a", "192k", f], check=True)
    else:
        j = _ytdlp("-j", "--skip-download", src)
        d = json.loads(j.stdout.splitlines()[-1]) if j.returncode == 0 and j.stdout.strip() else {}
        title = title or d.get("track") or d.get("title") or "audio"
        artist = artist or d.get("artist") or d.get("channel") or ""
        tid = _id("own " + artist, title)
        f = _download(src, tid)
        if not f:
            raise SystemExit(f"couldn't get audio from {src}")
    lib["tracks"] = [t for t in lib["tracks"] if t["id"] != tid]
    t = dict(id=tid, artist=artist, title=title, genre="", source=src if not os.path.exists(src) else "your file",
             own=True, trending=False, added=datetime.date.today().isoformat(), used=[], file=f,
             length=_probe(f), bpm=_bpm(f), lufs=_lufs(f))
    lib["tracks"].append(t); save(lib)
    print(f"added {tid}: {artist + ' - ' if artist else ''}{title} ({t['length']}s, {t['bpm']} bpm)")


def ls(args):
    lib = load(); q = None
    if "--find" in args:
        q = args[args.index("--find") + 1].lower()
    rows = [t for t in lib["tracks"] if ("--own" not in args or t.get("own"))
            and ("--trending" not in args or t.get("trending"))
            and (not q or q in f"{t['artist']} {t['title']}".lower())]
    rows.sort(key=lambda t: (not t.get("own"), -trend_score(t)))
    for t in rows:
        tag = "own" if t.get("own") else (t.get("momentum") or f"#{t.get('rank')}") if t.get("trending") else "old"
        have = "" if t.get("file") and os.path.exists(t["file"]) else "  (no audio)"
        print(f"{tag:>9}  {t.get('bpm') or '?':>3} bpm  {t['artist'] + ' - ' if t['artist'] else ''}{t['title']}"
              f"  [{t['id']}]{have}")
    print(f"{len(rows)} tracks")


def remove(tid):
    lib = load(); t = next((t for t in lib["tracks"] if t["id"] == tid), None)
    if not t:
        raise SystemExit(f"no track {tid}")
    if t.get("file") and os.path.exists(t["file"]):
        os.remove(t["file"])
    lib["tracks"].remove(t); save(lib); print(f"removed {tid}")


# ------------------------------------------------------------------ pick
MOMENTUM = {"rising": 1.0, "new": 0.9, "steady": 0.6, "own": 0.7, "chart": 0.25, "fading": 0.05}


def niche_sounds():
    """{track id: [(outlier, account)]}: songs used by videos that beat their creator's normal (`ugc hooks scan`)."""
    try:
        from . import hooks
        c = hooks.db()
        rows = c.execute("select sound, outlier, account from hooks where role='proven' and sound is not null "
                         f"and niche not like '{hooks.MINE}%'").fetchall()
        c.close()
    except Exception:
        return {}
    out = {}
    for snd, o, a in rows:
        artist, _, title = snd.partition(" - ")
        if title and "original sound" not in title.lower():
            out.setdefault(_id(artist, title), []).append((o, a))
            out.setdefault(_id("", title), []).append((o, a))
    return out


def trend_score(t, niche=None):
    m = MOMENTUM.get(t.get("momentum") or ("own" if t.get("own") else "steady"), 0.6)
    spread = min(len(t.get("countries") or []), 6) / 6
    score = m * (0.6 + 0.4 * spread) if t.get("tiktok", True) and not t.get("own") else m
    if niche and (t["id"] in niche or _id("", t["title"]) in niche):
        score += 0.15
    return round(score, 3)


def why(t, niche=None):
    """A few words on why a track is in the running."""
    if t.get("own"):
        w = "your own audio"
    elif not t.get("tiktok", True):
        w = "Spotify chart (not a TikTok trend)"
    else:
        n = len(t.get("countries") or [])
        w = f"{t.get('momentum', 'steady')} on TikTok, in {n} chart{'s' if n != 1 else ''}"
    hits = (niche or {}).get(t["id"]) or (niche or {}).get(_id("", t["title"]))
    if hits:
        o, a = max(hits)
        w += f"; used in a {o:.0f}x video by {a}"
    return w


def rising(n=15, holiday=False):
    lib = load(); niche = niche_sounds()
    rows = [t for t in lib["tracks"] if t.get("trending") and t.get("momentum") in ("rising", "new")
            and (holiday or not HOLIDAY.search(f"{t['title']} {t.get('genre', '')}"))]
    rows.sort(key=lambda t: -trend_score(t, niche))
    for t in rows[:n]:
        have = "" if t.get("file") and os.path.exists(t["file"]) else "  (no audio yet)"
        print(f"{t['momentum']:>7}  {t['artist'] + ' - ' if t['artist'] else ''}{t['title']}  ({why(t, niche)}){have}")
    if not rows:
        print("nothing rising yet: run `ugc audio trending` (momentum gets sharper after a few days of snapshots)")


def pick(proj, own_only=False, apply=False, top=40, holiday=False):
    import numpy as np
    from . import beats
    cfg = config.load(proj)
    clips = json.load(open(os.path.join(proj, "work", "clips.json")))
    total = clips["total"]
    cuts = np.array([c["pieces"][0]["out"] for c in clips["clips"][1:]])
    client = os.path.basename(os.path.dirname(os.path.dirname(proj)))
    lib = load(); today = datetime.date.today()
    pool = [t for t in lib["tracks"] if t.get("file") and os.path.exists(t["file"])
            and (t.get("own") or t.get("trending")) and (not own_only or t.get("own"))]
    if not holiday:                                            # holiday songs only when asked (--holiday)
        pool = [t for t in pool if not HOLIDAY.search(f"{t['title']} {t.get('genre', '')}")]
    pool = [t for t in pool if t.get("momentum") != "fading"] or pool     # past their peak: never, unless nothing else
    if not pool:
        raise SystemExit("no tracks with audio yet: ugc audio trending, or ugc audio add <file>")
    niche = niche_sounds()
    pool.sort(key=lambda t: -trend_score(t, niche))
    age = (today - datetime.date.fromisoformat(lib.get("refreshed", "2000-01-01"))).days
    if age > 3:
        print(f"note: the trending charts are {age} days old; `ugc audio trending` refreshes them (and their momentum)")
    scored = []
    for t in pool[:top]:
        recent = [u for u in t.get("used", []) if u.get("client") == client and
                  (today - datetime.date.fromisoformat(u["date"])).days < 21]
        try:
            bt, bpm, _ = beats.beats(t["file"])
        except Exception:
            continue
        best = 0
        for off in np.arange(0, max(0.01, min((bt[-1] if len(bt) else 0) - total, 60)), 0.05):
            b = bt[(bt >= off) & (bt <= off + total)] - off
            if len(b) and len(cuts):
                best = max(best, int((np.min(np.abs(cuts[:, None] - b[None, :]), axis=1) <= 0.05).sum()))
        on_beat = best / len(cuts) if len(cuts) else 0
        trend = trend_score(t, niche)
        score = 0.55 * on_beat + 0.45 * trend - (0.6 if recent else 0)
        scored.append((score, on_beat, t))
    scored.sort(key=lambda x: -x[0])
    print(f"best tracks for {os.path.basename(proj)} ({total:.1f}s, {len(cuts)} cuts):")
    for s, ob, t in scored[:5]:
        print(f"  {s:.2f}  {ob:>4.0%} of cuts on a beat  {why(t, niche):<34} {t['artist'] + ' - ' if t['artist'] else ''}{t['title']}")
    if not scored:
        raise SystemExit("no track could be analysed")
    best = scored[0][2]
    if apply:
        _apply(proj, best, cfg, client)
    return best


def _lufs(path, af="anull", ss=None, dur=None):
    cmd = ["ffmpeg", "-nostats"] + (["-ss", str(ss)] if ss else []) + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-af", f"{af},ebur128", "-f", "null", "-"]
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", subprocess.run(cmd, capture_output=True, text=True).stderr)
    return float(m[-1]) if m else None


def _apply(proj, t, cfg, client):
    """Set the track `library_below` LU under this edit's voice (songs are mastered at very different levels)."""
    A = cfg.get("audio") or {}
    voice = _lufs(os.path.join(proj, "work", "cut.mov"), A.get("voice_chain", "anull"))
    song = t.get("lufs") or _lufs(t["file"])
    below = A.get("library_below", 16)
    db = round(voice - below - song, 1) if voice is not None and song is not None else -14.0
    p = os.path.join(proj, "project.toml")
    txt = open(p).read() if os.path.exists(p) else ""
    line = f'music = "{t["file"]}"   # {t["artist"] + " - " if t["artist"] else ""}{t["title"]} (ugc audio pick)\n' \
           f"music_db = {db}   # {below} LU under the voice\n"
    if re.search(r"^\[audio\]", txt, re.M):
        txt = re.sub(r"^music\s*=.*\n?|^music_db\s*=.*\n?", "", txt, flags=re.M)
        txt = re.sub(r"^\[audio\]\n", "[audio]\n" + line, txt, flags=re.M)
    else:
        txt = txt.rstrip() + ("\n\n" if txt.strip() else "") + "[audio]\n" + line
    open(p, "w").write(txt)
    lib = load()
    for x in lib["tracks"]:
        if x["id"] == t["id"]:
            x.setdefault("used", []).append({"client": client, "project": os.path.basename(proj),
                                              "date": datetime.date.today().isoformat()})
    save(lib)
    print(f"   -> project.toml [audio] music = {t['title']} at {db} dB ({below} LU under the voice); render again to hear it")


def main(args):
    if not args:
        raise SystemExit(__doc__)
    cmd, rest = args[0], args[1:]
    if cmd == "trending":
        n = int(rest[rest.index("--n") + 1]) if "--n" in rest else 200
        return trending(n, "--no-download" not in rest)
    if cmd == "add" and rest:
        name = rest[rest.index("--name") + 1] if "--name" in rest else None
        return add(rest[0], name)
    if cmd == "list":
        return ls(rest)
    if cmd == "rising":
        return rising(int(rest[rest.index("-n") + 1]) if "-n" in rest else 15, "--holiday" in rest)
    if cmd == "remove" and rest:
        return remove(rest[0])
    if cmd == "pick" and rest:
        from .cli import _proj
        return pick(_proj(rest[0]), "--own" in rest, "--apply" in rest, holiday="--holiday" in rest)
    raise SystemExit(__doc__)
