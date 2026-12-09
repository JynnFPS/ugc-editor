"""Proven hooks: a bank of hooks from videos that beat their creator's normal views.

  ugc hooks scan <niche> <account> [<account> ...] [-n 40] [--top 6]
  ugc hooks top [<niche>] [-n 15] [--kind <type>] [--min-views 10000]
  ugc hooks types [<niche>] [--client <Client>] [--platform tiktok|instagram]
  ugc hooks suggest [<niche>] [--client <Client>]      JSON for /trial: proven hooks + what works
  ugc hooks mine [<Client> | me]                       read the hooks of your own posts (the "yours" column)
  ugc hooks import                                     add hooks from earlier /research runs
  ugc hooks niches | forget <niche> | retag

account: @handle or tiktok:@handle (TikTok, full history, no sign-in), instagram:@handle (Instagram's Reels
tab: about 12 reels signed out), or a profile link.

A big account getting its usual views proves nothing; a video getting 5x its creator's usual views does.
So every video gets an outlier score = its views / the median views of that creator's recent videos
(videos under 3 days old are left out: their views are still climbing). `scan` reads the hook of each
creator's top outliers, plus a few of their flops for contrast: the words on screen in the first 2 s
(macOS Vision, tools/ocr.swift; text that stays on screen, not word-by-word captions), the first words
spoken, and the post caption. Each hook gets a type (callout, POV, question, ...), and `types` shows which
types beat their creators' normal and which flop, next to how each type did on your own posts
(from `ugc perf`). Stored in ~/.ugc-editor/performance.db (table hooks), never in the repo.
"""
import datetime
import glob
import json
import os
import re
import statistics
import subprocess
import tempfile
import time

from . import config, media, perf

TOOLS = os.path.join(os.path.dirname(__file__), "..", "..", "tools")
OCR_BIN = os.path.join(config.USER_DIR, "bin", "ocr")
SCHEMA = """create table if not exists hooks(url text primary key, platform text, account text, niche text,
  views int, acct_median int, outlier real, role text, onscreen text, spoken text, caption text, hook text,
  kind text, posted int, length real, scanned int)"""
PROVEN, FLOP = 2.0, 0.6            # outlier score: at least 2x the creator's median / at most 0.6x

# ---------------------------------------------------------------- hook types
TYPES = [
    ("POV", r"^\s*pov\b"),
    ("open loop", r"\b(keep watching|watch (?:till|until|to) the end|wait (?:for it|till|until)|stay (?:till|until)|"
                  r"you won'?t believe|by the end of this|in \d+ seconds|watch this before)\b"),
    ("you scenario", r"^\s*(?:so )?(?:you|your) (?!guys|all\b)\w+"),
    ("callout", r"^\s*(if you(?:'re| are| have| ever)|attention|calling all|this is for|to (?:all|every)|"
                r"(?:all |every )?(?:\w+ ){0,2}(?:students|girls|guys|moms|dads|parents|people|creators|founders|"
                r"gamers|engineers|nurses|teachers|developers|devs|designers|marketers|introverts|couples|"
                r"besties|friends|ladies|men|women|kids|teens|freshmen|seniors|owners|lovers|fans|majors|"
                r"nerds|girlies|boys)\b(?:[!,:]| who| that| need| should| this| please| you| if| when| are|$))"),
    ("warning", r"\b(stop|don'?t|never|mistakes?|worst|avoid|wish i (?:knew|had)|before you|red flags?|"
                r"nobody (?:tells|talks)|no one (?:tells|talks)|warning)\b"),
    ("question", r"\?|^\s*(how|why|what|which|who|did you|do you|have you|would you|are you|is it|can you)\b"),
    ("result", r"\b(i (?:made|got|went|grew|lost|earned|built|saved|gained|hit|passed|aced)|from \S+ to|\$\d|"
               r"\d+ ?(?:k|m|million|followers|days|weeks|months) (?:later|in))\b"),
    ("list", r"^\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b|\b\d+ (?:ways|things|tips|apps|"
             r"websites|habits|reasons|steps|tools|signs|books|hacks)\b"),
    ("secret", r"\b(secret|hack|trick|hidden|nobody knows|no one knows|underrated|gatekeep|game ?changer|"
               r"this is how|here'?s how|the reason|you'?ve been|you (?:need|have) to (?:try|see|know))\b"),
    ("story", r"^\s*(i |i'm |i've |so i|my |when i|yesterday|today i|last (?:week|night|year)|me )"),
]
TYPE_NAMES = ["comment reply"] + [t for t, _ in TYPES] + ["statement"]


REPLY = re.compile(r"^\s*reply(?:ing)? to .{0,40}?'?s comment\s*", re.I)


def kind(text):
    t = (text or "").lower().replace("’", "'").strip()
    if not t:
        return "no hook"
    if REPLY.match(t):
        return "comment reply"
    for name, rx in TYPES:
        if re.search(rx, t):
            return name
    words = t.split()                       # stray text before the hook (a formula, a sticker): look past it
    for i in range(1, min(5, len(words))):
        rest = " ".join(words[i:])
        for name, rx in TYPES[:4]:          # only the types that start a sentence: POV, open loop, you, callout
            if re.search(rx, rest):
                return name
    return "statement"


# ---------------------------------------------------------------- reading a hook
def _ocr_tool():
    src = os.path.join(TOOLS, "ocr.swift")
    if not os.path.exists(OCR_BIN) or os.path.getmtime(OCR_BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(OCR_BIN), exist_ok=True)
        subprocess.run(["swiftc", "-O", src, "-o", OCR_BIN], check=True, capture_output=True)
    return OCR_BIN


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def onscreen(vid, times=(0.6, 1.4, 2.2, 3.0)):
    """The text overlay of the opening: lines that stay on screen in at least 2 of the frames
    (word-by-word captions change every frame, so they drop out). Top to bottom."""
    tmp = tempfile.mkdtemp()
    pics = []
    for i, t in enumerate(times):
        p = os.path.join(tmp, f"{i}.png")
        media.run([media.FF, "-v", "error", "-y", "-ss", str(t), "-i", vid, "-frames:v", "1", "-vf", "scale=720:-2", p])
        if os.path.exists(p):
            pics.append(p)
    if not pics:
        return ""
    out = subprocess.run([_ocr_tool(), *pics], capture_output=True, text=True).stdout
    frames = []
    for ln in out.splitlines():
        try:
            frames.append([l for l in json.loads(ln)["lines"] if l["conf"] >= 0.5 and 0.04 < l["y"] < 0.88
                           and len(_norm(l["text"])) >= 2 and "@" not in l["text"] and "tiktok" not in l["text"].lower()
                           and not re.search(r"(^|\s)reply$", l["text"].strip(), re.I)])
        except (ValueError, KeyError):
            pass
    seen = {}
    for f in frames:
        for l in f:
            seen.setdefault(_norm(l["text"]), []).append(l)
    keep = [v[0] for k, v in seen.items() if len(v) >= min(2, len(frames))]
    keep.sort(key=lambda l: (round(l["y"], 2), l["x"]))
    return re.sub(r"\s+", " ", " ".join(l["text"] for l in keep)).strip()[:200]


def spoken(vid, secs=5.0):
    """The first words said (WhisperX small, first 5 s)."""
    from . import refs
    import whisperx
    a = whisperx.load_audio(vid)[: int(secs * 16000)]
    if len(a) < 8000:
        return ""
    segs = refs._model().transcribe(a, batch_size=8).get("segments", [])
    return " ".join(s["text"].strip() for s in segs)[:200]


def pick(on, sp, cap=""):
    """The hook: the on-screen text if it says something (4+ words) and isn't just the spoken words captioned,
    else the first words said."""
    ow = _norm(on or "").split()
    said = set(_norm(sp or "").split())
    captions = ow and sum(w in said for w in ow) / len(ow) >= 0.6
    if len(ow) >= 4 and not captions:
        return on
    return sp or on or cap


def retag():
    """Re-pick every hook and its type (after the rules here change)."""
    c = db(); n = 0
    for url, on, sp, cap in c.execute("select url, onscreen, spoken, caption from hooks").fetchall():
        h = pick(on, sp, cap) if (on is not None or sp) else None
        if h is None:
            h = c.execute("select hook from hooks where url=?", (url,)).fetchone()[0]
        c.execute("update hooks set hook=?, kind=? where url=?", (h, kind(h), url)); n += 1
    c.commit(); c.close()
    print(f"retagged {n} hooks")


def _download(url, tmp):
    f = os.path.join(tmp, re.sub(r"\W", "", url[-20:]) + ".mp4")
    perf._ytdlp("-f", "worst[ext=mp4][height>=480]/worst[ext=mp4]/worst", "-o", f, url)
    return f if os.path.exists(f) else None


# ---------------------------------------------------------------- listing a creator
def _target(a):
    a = a.strip()
    if m := re.search(r"instagram\.com/([\w.]+)", a):
        return "instagram", "@" + m.group(1)
    if m := re.search(r"tiktok\.com/@([\w.]+)", a):
        return "tiktok", "@" + m.group(1)
    pl, _, h = a.rpartition(":")
    pl = {"ig": "instagram", "instagram": "instagram", "tt": "tiktok", "tiktok": "tiktok", "": "tiktok"}.get(pl.lower())
    if not pl or not re.fullmatch(r"@?[\w.]+", h):
        raise SystemExit(f"not an account: {a}  (use @handle, tiktok:@handle or instagram:@handle)")
    return pl, "@" + h.lstrip("@")


PAID = re.compile(r"#(ad|ads|sponsored|spon|partner|\w+partner|paidpartnership|collab)\b|paid partnership|"
                  r"\b(sponsored by|in partnership with|use (?:my )?code)\b", re.I)


def _videos(pl, acct, n):
    """[{url, views, posted, caption, length}] newest first."""
    if pl == "tiktok":
        return [dict(url=u, **s) for u, s in perf._tiktok(acct, n)]
    return [dict(url=u, views=v, posted=None, caption="", length=None, sound=None) for u, v in perf._reels_tab(acct, n)]


def db():
    c = perf.db()
    c.execute(SCHEMA)
    if "sound" not in [r[1] for r in c.execute("pragma table_info(hooks)")]:
        c.execute("alter table hooks add column sound text")       # the song the video used (TikTok)
    return c


def scan(niche, accts, n=40, top=6, flops=3, every=False):
    c = db()
    tmp = tempfile.mkdtemp()
    now = time.time()
    added = 0
    for a in accts:
        pl, acct = _target(a)
        vids = [v for v in _videos(pl, acct, n) if v.get("views") is not None]
        paid = [v for v in vids if PAID.search(v.get("caption") or "")]
        vids = [v for v in vids if v not in paid]                  # boosted ads: views bought, not earned
        old = [v for v in vids if not v.get("posted") or now - v["posted"] > 3 * 86400]
        if len(old) < 6:
            print(f"{pl} {acct}: only {len(old)} videos with views, not enough to know its normal; skipped"); continue
        med = statistics.median(v["views"] for v in old)
        for v in old:
            v["outlier"] = round(v["views"] / max(med, 1), 2)
        old.sort(key=lambda v: -v["outlier"])
        chosen = [(v, "proven") for v in old[:top] if v["outlier"] >= PROVEN]
        chosen += [(v, "flop") for v in old[::-1][:flops] if v["outlier"] <= FLOP]
        if every:                                                  # your own accounts: read every video
            chosen = [(v, "proven" if v["outlier"] >= PROVEN else "flop" if v["outlier"] <= FLOP else "normal") for v in old]
        print(f"{pl} {acct}: {len(old)} videos ({len(paid)} paid posts left out), median {int(med):,} views; reading {len(chosen)} hooks "
              f"({sum(r == 'proven' for _, r in chosen)} outliers, {sum(r == 'flop' for _, r in chosen)} flops)")
        for v, role in chosen:
            if c.execute("select 1 from hooks where url=? and onscreen is not null", (v["url"],)).fetchone():
                c.execute("update hooks set views=?, acct_median=?, outlier=?, role=?, niche=?, sound=? where url=?",
                          (v["views"], int(med), v["outlier"], role, niche, v.get("sound"), v["url"])); continue
            f = _download(v["url"], tmp)
            if not f:
                print(f"   couldn't download {v['url']}"); continue
            if not any(st.get("codec_type") == "video" and st.get("codec_name") not in ("mjpeg", "png")
                       for st in media.probe(f).get("streams", [])):
                print(f"   skip {v['url']}: a photo post"); os.remove(f); continue
            try:
                on, sp = onscreen(f), spoken(f)
            except Exception as e:
                print(f"   skip {v['url']}: {str(e).splitlines()[0][:80]}"); continue
            cap = (v.get("caption") or "").strip().splitlines()[0][:200] if v.get("caption") else ""
            hook = pick(on, sp, cap)
            c.execute("insert or replace into hooks (url, platform, account, niche, views, acct_median, outlier, role, onscreen, spoken, caption, hook, kind, posted, length, scanned) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (v["url"], pl, acct, niche, v["views"], int(med), v["outlier"], role, on, sp, cap, hook,
                       kind(hook), v.get("posted"), v.get("length") or media.duration(f), int(now)))
            c.execute("update hooks set sound=? where url=?", (v.get("sound"), v["url"]))
            c.commit(); added += 1
            print(f"   {v['outlier']:>5.1f}x {v['views']:>10,}  [{kind(hook)}] {hook[:90]}")
            os.remove(f)
        c.commit()                                                 # updates to hooks already in the bank
    c.close()
    print(f"\n{added} hooks added to '{niche}'. `ugc hooks top {niche}` lists them, `ugc hooks types {niche}` shows what works.")


def import_research():
    """Hooks from earlier /research runs (their summary.json): outlier vs the median of that research set."""
    c = db(); added = 0
    for p in glob.glob(os.path.join(config.root(), "**", "references", "research", "*", "summary.json"), recursive=True):
        S = json.load(open(p))
        reels = [r for r in S.get("reels", []) if r.get("views")]
        if len(reels) < 5:
            continue
        med = statistics.median(r["views"] for r in reels)
        parts = p.split(os.sep)
        niche = parts[parts.index("references") - 1]
        for r in reels:
            o = round(r["views"] / max(med, 1), 2)
            hook = r.get("hook") or r.get("first_line") or ""
            role = "proven" if o >= PROVEN else "flop" if o <= FLOP else "normal"
            cur = c.execute("insert or ignore into hooks (url, platform, account, niche, views, acct_median, outlier, role, onscreen, spoken, caption, hook, kind, posted, length, scanned) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (r["url"], "instagram", S.get("label"), niche, r["views"], int(med), o, role, None, hook,
                       (r.get("caption") or "").split("\n")[0][:200], hook, kind(hook), None, r.get("length_s"), int(time.time())))
            added += cur.rowcount
    c.commit(); c.close()
    print(f"imported from research: {added} rows")


# ---------------------------------------------------------------- reading the bank
MINE = "mine:"                    # niche of your own posts: mine:me, mine:<Client>


def _where(niche, platform=None):
    w = [(k, v) for k, v in (("niche", niche), ("platform", platform)) if v]
    q = " and ".join([f"{k}=?" for k, _ in w] + ([] if niche else [f"niche not like '{MINE}%'"]))  # the bank never mixes in your own
    return " where " + q, tuple(v for _, v in w)


def top(niche=None, n=15, kind_=None, min_views=10000):
    c = db()
    w, a = _where(niche)
    q = f"select hook, kind, outlier, views, account, platform, url, onscreen, spoken from hooks{w}" + \
        " and role='proven' and views>=?" + (" and kind=?" if kind_ else "") + \
        " order by outlier desc limit ?"
    rows = c.execute(q, a + (min_views,) + ((kind_,) if kind_ else ()) + (n,)).fetchall()
    c.close()
    return [dict(zip(["hook", "type", "outlier", "views", "account", "platform", "url", "onscreen", "spoken"], r)) for r in rows]


def _own(client, platform=None):
    """Your posts by hook type (from `ugc hooks mine`): each post's views / your median on that platform."""
    c = db()
    w, a = _where(MINE + (client or perf.ME), platform)
    rows = c.execute(f"select kind, outlier from hooks{w}", a).fetchall()
    c.close()
    out = {}
    for k, o in rows:
        out.setdefault(k, []).append(o)
    return {k: {"posts": len(v), "vs_your_median": round(statistics.median(v), 2)} for k, v in out.items()}


def _own_exports(client, platform=None):
    """(unused: exports only know the hook of trial versions) Your posts by hook type from the export log."""
    c = perf.db()
    q = ("select e.hook, e.first_line, p.views, p.platform, p.client from posts p join exports e on e.file=p.export_file "
         "where p.views is not null" + (" and p.client=?" if client else ""))
    rows = c.execute(q, (client,) if client else ()).fetchall()
    if platform:
        rows = [r for r in rows if (r[3] or "instagram") == platform]
    c.close()
    meds = {}
    for _, _, v, pl, _ in rows:
        meds.setdefault(pl or "instagram", []).append(v)
    meds = {k: statistics.median(v) for k, v in meds.items()}
    out = {}
    for h, fl, v, pl, _ in rows:
        out.setdefault(kind(h or fl), []).append(v / max(meds[pl or "instagram"], 1))
    return {k: {"posts": len(v), "vs_your_median": round(statistics.median(v), 2)} for k, v in out.items()}


def types(niche=None, client=None, platform=None):
    c = db()
    w, a = _where(niche, platform)
    rows = c.execute(f"select kind, role, outlier from hooks{w}", a).fetchall()
    c.close()
    by = {}
    for k, role, o in rows:
        d = by.setdefault(k, {"proven": 0, "flop": 0, "scores": []})
        d[role] = d.get(role, 0) + 1
        d["scores"].append(o)
    own = _own(client, platform)
    tot_p = sum(d["proven"] for d in by.values()) or 1
    tot_f = sum(d["flop"] for d in by.values()) or 1
    out = []
    for k in TYPE_NAMES + ["no hook"]:
        d = by.get(k)
        if not d and k not in own:
            continue
        d = d or {"proven": 0, "flop": 0, "scores": []}
        out.append({"type": k, "outliers": d["proven"], "flops": d["flop"],
                    "outlier_share": round(d["proven"] / tot_p, 2), "flop_share": round(d["flop"] / tot_f, 2),
                    "median_score": round(statistics.median(d["scores"]), 2) if d["scores"] else None,
                    "yours": own.get(k)})
    out.sort(key=lambda r: -(r["outlier_share"] - r["flop_share"]))
    return out


def suggest(niche=None, client=None):
    return {"niche": niche, "proven_hooks": top(niche, 20),
            "types": {pl: types(niche, client, pl) for pl in perf.PLATFORMS},
            "how_to_read": "outlier = views / that creator's median views (2x+ = proven). outlier_share vs flop_share: "
                           "a type that is common among outliers and rare among flops works in this niche. "
                           "yours.vs_your_median: how that type did on your own posts (1.0 = your normal)."}


def niches():
    c = db()
    rows = c.execute("select niche, count(*), sum(role='proven'), count(distinct account), max(scanned) from hooks group by niche").fetchall()
    c.close()
    return rows


def main(args):
    if not args or args[0] in ("-h", "--help"):
        print(__doc__); return
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    flags = ("-n", "--top", "--kind", "--min-views", "--client", "--platform")
    pos = [a for i, a in enumerate(args) if a not in flags and not (i and args[i - 1] in flags)]
    cmd, rest = pos[0], pos[1:]
    if cmd == "scan":
        if len(rest) < 2:
            raise SystemExit("ugc hooks scan <niche> <account> [<account> ...]")
        scan(rest[0], rest[1:], int(opt("-n", 40)), int(opt("--top", 6)))
    elif cmd == "top":
        rows = top(rest[0] if rest else None, int(opt("-n", 15)), opt("--kind", None), int(opt("--min-views", 10000)))
        if "--json" in args:
            print(json.dumps(rows, indent=1)); return
        for r in rows:
            said = f"  (said: {r['spoken'][:80]})" if r["spoken"] and r["spoken"] != r["hook"] else ""
            print(f"{r['outlier']:>5.1f}x {r['views']:>10,}  [{r['type']}] {r['hook']}{said}\n{'':18}{r['account']} {r['url']}")
        if not rows:
            print("no proven hooks yet: `ugc hooks scan <niche> @creator ...`")
    elif cmd == "types":
        rows = types(rest[0] if rest else None, opt("--client", None), opt("--platform", None))
        if "--json" in args:
            print(json.dumps(rows, indent=1)); return
        print(f"{'type':<14} {'outliers':>8} {'flops':>6}  {'median':>6}  yours")
        for r in rows:
            y = f"{r['yours']['vs_your_median']}x over {r['yours']['posts']} posts" if r["yours"] else ""
            print(f"{r['type']:<14} {r['outliers']:>8} {r['flops']:>6}  {r['median_score'] or '':>6}  {y}")
    elif cmd == "suggest":
        print(json.dumps(suggest(rest[0] if rest else None, opt("--client", None)), indent=1))
    elif cmd == "forget":
        c = db(); c.execute("delete from hooks where niche=?", (rest[0],)); c.commit(); c.close()
        print(f"forgot every hook in '{rest[0]}'")
    elif cmd == "mine":
        who = rest[0] if rest else perf.ME
        accts = [f"{pl}:{a}" for pl, a in perf.accounts(who)]
        if not accts:
            raise SystemExit(f"no posting accounts for {who}: `ugc perf accounts {who} tiktok @you`")
        scan(MINE + who, accts, int(opt("-n", 40)), every=True)
    elif cmd == "retag":
        retag()
    elif cmd == "import":
        import_research()
    elif cmd == "niches":
        for nm, cnt, pr, ac, at in niches():
            nm = nm.replace(MINE, "your own posts: ") if nm.startswith(MINE) else nm
            print(f"{nm}: {cnt} hooks ({pr} proven) from {ac} creators, scanned {datetime.date.fromtimestamp(at)}")
    else:
        raise SystemExit(__doc__)
