"""Music library: trending songs + your own audio, and a picker that fits a track to an edit.

  ugc audio trending [--n 200] [--no-download]   refresh the trending list and download what's missing
  ugc audio add <file | Instagram reel link | YouTube link> [--name "Title - Artist"]   add your own
  ugc audio list [--own | --trending] [--find text]
  ugc audio pick <project> [--own] [--holiday] [--apply]   best track for this edit (beats on its cuts, trending, not
                                                 used lately by the campaign; holiday songs only with --holiday); --apply writes it
  ugc audio remove <id>

Trending list (refreshed with `trending`, about weekly): Tokchart's free top 10 TikTok songs and sounds for
the US, UK, Canada and Australia, then the Spotify US daily top 200 (kworb.net) to fill up to --n.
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
def _tokchart(kind, country):
    """[(artist, title, genre)] from a Tokchart page's ItemList (the free top 10)."""
    t = _get(f"https://tokchart.com/tiktok-trending-{kind}/{country}")
    out = []
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try:
            d = json.loads(blob)
        except ValueError:
            continue
        me = d.get("mainEntity") if isinstance(d, dict) else None
        if not isinstance(me, dict) or me.get("@type") != "ItemList":
            continue
        for it in me.get("itemListElement", []):
            rec = it.get("item") if isinstance(it.get("item"), dict) else {}
            by = rec.get("byArtist") or []
            by = [by] if isinstance(by, dict) else by
            artist = ", ".join(a.get("name", "") for a in by if isinstance(a, dict)).replace(" Official", "")
            if rec.get("name"):
                out.append((html.unescape(artist), html.unescape(rec["name"]), rec.get("genre", "")))
    if not out and kind == "sounds":                           # sounds page: names in /sounds/<artist>-<title>_<id>
        for slug in dict.fromkeys(re.findall(r'href="https://tokchart.com/sounds/([^"_]+)_\d+"', t)):
            out.append(("", slug.replace("-", " "), ""))
    return out


def _kworb(n=200):
    t = _get("https://kworb.net/spotify/country/us_daily.html")
    out = []
    for a, b in re.findall(r'<a href="../artist/[^"]+">(.*?)</a> - <a href="../track/[^"]+">(.*?)</a>', t):
        out.append((html.unescape(a), html.unescape(re.sub(r"<[^>]+>", "", b)), ""))
    return out[:n]


def trending_list(n=200):
    seen, out = set(), []
    for kind in ("songs", "sounds"):
        for c in TOK:
            try:
                rows = _tokchart(kind, c)
            except Exception as e:
                print(f"   tokchart {kind}/{c}: {e}"); rows = []
            for i, (a, t, g) in enumerate(rows, 1):
                k = _id(a, t)
                if k not in seen and "original sound" not in t.lower():
                    seen.add(k); out.append(dict(id=k, artist=a, title=t, genre=g, source=f"TikTok {kind} {c} #{i}"))
    try:
        for i, (a, t, g) in enumerate(_kworb(400), 1):
            k = _id(a, t)
            if k not in seen and len(out) < n:
                seen.add(k); out.append(dict(id=k, artist=a, title=t, genre=g, source=f"Spotify US daily #{i}"))
    except Exception as e:
        print(f"   kworb: {e}")
    return out[:n]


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
    print(f"trending list: {len(rows)} tracks")
    for rank, r in enumerate(rows, 1):
        t = have.get(r["id"])
        if not t:
            t = dict(r, own=False, added=today, used=[]); lib["tracks"].append(t); have[r["id"]] = t
        t.update(source=r["source"], rank=rank, trending=True, seen=today, genre=r.get("genre") or t.get("genre", ""))
    save(lib)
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
    rows.sort(key=lambda t: (not t.get("own"), t.get("rank") or 999))
    for t in rows:
        tag = "own" if t.get("own") else f"#{t.get('rank')}" if t.get("trending") else "old"
        have = "" if t.get("file") and os.path.exists(t["file"]) else "  (no audio)"
        print(f"{tag:>5}  {t.get('bpm') or '?':>3} bpm  {t['artist'] + ' - ' if t['artist'] else ''}{t['title']}"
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
    if not pool:
        raise SystemExit("no tracks with audio yet: ugc audio trending, or ugc audio add <file>")
    pool.sort(key=lambda t: (not t.get("own"), t.get("rank") or 999))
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
        trend = 0.7 if t.get("own") else 1 - (t.get("rank") or 200) / 220
        score = 0.55 * on_beat + 0.45 * trend - (0.6 if recent else 0)
        scored.append((score, on_beat, t))
    scored.sort(key=lambda x: -x[0])
    print(f"best tracks for {os.path.basename(proj)} ({total:.1f}s, {len(cuts)} cuts):")
    for s, ob, t in scored[:5]:
        tag = "own" if t.get("own") else f"trending #{t.get('rank')}"
        print(f"  {s:.2f}  {ob:>4.0%} of cuts on a beat  {tag:<12} {t['artist'] + ' - ' if t['artist'] else ''}{t['title']}")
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
    if cmd == "remove" and rest:
        return remove(rest[0])
    if cmd == "pick" and rest:
        from .cli import _proj
        return pick(_proj(rest[0]), "--own" in rest, "--apply" in rest, holiday="--holiday" in rest)
    raise SystemExit(__doc__)
