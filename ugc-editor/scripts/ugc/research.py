"""Research a creator or a niche: pull their recent reels and measure how they're edited.

  ugc research <target> [--client Name] [-n 8] [--name label] [--max-len 180]

  target  Instagram reel links (one or more), or one Instagram account (@handle or profile link).
          Reel links work signed out. An account works signed out too, but Instagram then shows only
          about its first 12 posts; `ugc browser login https://www.instagram.com` (you sign in) shows more.

Writes <Client>/references/research/<label>/ (or <root>/references/research/<label>/):
  <handle>_<id>/        one folder per reel: video.mp4, sheet.jpg (a frame per cut), transcript.txt, stats.json
  overview.jpg          one row per reel: frames at 0.2 s, 1 s, 2.5 s, 40 %, 70 %, 90 % (cyan line = our caption line)
  summary.json          every reel's numbers + the medians
  report.md             the table, the spoken hooks and the captions, ready for Claude to write style.md
"""
import json
import os
import re
import shutil
import time
import statistics

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config, media, refs, web

ROOT = os.path.join(config.root(), "references", "research")
TW, TH = 216, 384


def _ig_links(url, n):
    """Reel links from an Instagram account's Reels tab, with the editor browser."""
    from playwright.sync_api import sync_playwright
    web._ensure_browser()
    links = []
    with sync_playwright() as p:
        ctx = web.context(p)
        if not any(c["name"] == "sessionid" for c in ctx.cookies() if "instagram" in c["domain"]):
            print("note: not signed in to Instagram, so only the account's first ~12 posts are visible.")
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(3500)
        for _ in range(25):
            hrefs = page.eval_on_selector_all("a[href*='/reel/'], a[href*='/p/']", "els => els.map(e => e.getAttribute('href'))")
            for h in hrefs:
                m = re.search(r"/(reel|p)/([\w-]+)", h or "")
                if m:
                    u = f"https://www.instagram.com/{m.group(1)}/{m.group(2)}/"
                    if u not in links:
                        links.append(u)
            if len(links) >= n * 2:
                break
            page.mouse.wheel(0, 2500); page.wait_for_timeout(1500)
        ctx.close()
    return links


def targets(args, n):
    """-> (label, [reel urls]). Instagram only: reel links, or one account."""
    reels = [a for a in args if re.search(r"instagram\.com/(?:[\w.]+/)?(?:reel|reels|p)/", a)]
    if reels:
        if len(reels) != len(args):
            raise SystemExit("give either reel links or one account, not both")
        owners = {m.group(1) for a in reels if (m := re.search(r"instagram\.com/([\w.]+)/(?:reel|p)/", a))}
        return (owners.pop() if len(owners) == 1 else time.strftime("reels-%Y-%m-%d")), reels
    if len(args) != 1 or not re.fullmatch(r"@?[\w.]+|(https?://)?(www\.)?instagram\.com/[\w.]+/?(\?.*)?", args[0].strip()):
        raise SystemExit("research takes Instagram reel links, or one Instagram account (@handle or profile link)")
    h = args[0].strip().split("instagram.com/")[-1].lstrip("@").strip("/").split("/")[0].split("?")[0]
    return h, _ig_links(f"https://www.instagram.com/{h}/reels/", n)


def _frame(vid, t):
    raw = media.run([media.FF, "-v", "error", "-ss", f"{max(t, 0):.2f}", "-i", vid, "-frames:v", "1",
                     "-vf", f"scale={TW}:{TH}:force_original_aspect_ratio=decrease,pad={TW}:{TH}:(ow-iw)/2:(oh-ih)/2",
                     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], text=False).stdout
    if len(raw) != TW * TH * 3:
        return Image.new("RGB", (TW, TH))
    return Image.fromarray(np.frombuffer(raw, np.uint8).reshape(TH, TW, 3))


def overview(rows, out):
    """rows: [(label, vid, dur)] -> one row of frames per reel."""
    lab = 150
    times = lambda d: [0.2, 1.0, 2.5, 0.4 * d, 0.7 * d, 0.9 * d]
    sh = Image.new("RGB", (lab + 6 * TW, len(rows) * TH), "white")
    dr = ImageDraw.Draw(sh)
    try:
        f = ImageFont.truetype(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts", "TikTokSans-Variable.ttf"), 18)
    except Exception:
        f = ImageFont.load_default()
    cy = round(1340 / 1920 * TH)
    for r, (label, vid, dur) in enumerate(rows):
        dr.multiline_text((8, r * TH + 10), "\n".join(re.findall(".{1,13}", label)), fill="black", font=f)
        for c, t in enumerate(times(dur)):
            x, y = lab + c * TW, r * TH
            sh.paste(_frame(vid, min(t, dur - 0.1)), (x, y))
            dr.line([(x, y + cy), (x + TW, y + cy)], fill=(0, 220, 255), width=1)
            dr.text((x + 4, y + 4), f"{t:.1f}s", fill="yellow", font=f, stroke_width=2, stroke_fill="black")
    sh.save(out, quality=85)


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


def research(args, client=None, n=8, name=None, max_len=180):
    label, links = targets(args, n)
    label = name or label
    base = os.path.join(client, "references", "research", label) if client else os.path.join(ROOT, label)
    os.makedirs(base, exist_ok=True)
    print(f"research {label}: {len(links)} links found, analysing up to {n} -> {base}")
    if not links:
        raise SystemExit("found no reels on that account. Paste reel links instead.")
    reels = []
    for url in links:
        if len(reels) >= n:
            break
        try:
            d, vid, info = refs.download(url, base=base)
        except Exception as e:                       # photo posts, private, removed
            print(f"   skip {url}: {str(e).splitlines()[0][:100]}"); continue
        dur = media.duration(vid) if media.probe(vid).get("streams") else 0
        if not 2 <= dur <= max_len:                  # not a short-form video (a full speech, a podcast)
            print(f"   skip {url}: {dur:.0f}s long (over {max_len:.0f}s, not short-form)")
            shutil.rmtree(d, ignore_errors=True); continue
        st = refs.analyze(d, vid)
        segs = st.pop("segments", [])
        reels.append({"url": url, "folder": os.path.basename(d), "vid": vid,
                      "views": info.get("view_count"), "likes": info.get("like_count"), "comments": info.get("comment_count"),
                      "date": info.get("upload_date"), "caption": (info.get("description") or "").strip()[:300],
                      "hook": " ".join(s["text"] for s in segs if s["start"] < 3.0)[:200],
                      "first_line": segs[0]["text"] if segs else "", **{k: st[k] for k in ("length_s", "cuts", "avg_shot_s", "words_per_s")},
                      "speech_share": round(sum(s["end"] - s["start"] for s in segs) / st["length_s"], 2) if st["length_s"] else 0})
    if not reels:
        raise SystemExit("none of the links were videos I could download.")
    overview([(f"{i + 1}. {r['folder']}", r["vid"], r["length_s"]) for i, r in enumerate(reels)], os.path.join(base, "overview.jpg"))
    keys = ("length_s", "cuts", "avg_shot_s", "words_per_s", "speech_share", "views", "likes")
    summary = {"label": label, "source": args, "reels": [{k: v for k, v in r.items() if k != "vid"} for r in reels],
               "median": {k: med([r[k] for r in reels]) for k in keys}}
    json.dump(summary, open(os.path.join(base, "summary.json"), "w"), indent=1)

    md = [f"# Research: {label}", "", f"Source: {' '.join(args)}  ", f"Reels analysed: {len(reels)}", "",
          "| # | length | cuts | avg shot | words/s | talking | views | likes | folder |", "|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(reels):
        md.append(f"| {i + 1} | {r['length_s']}s | {r['cuts']} | {r['avg_shot_s']}s | {r['words_per_s']} | {int(r['speech_share'] * 100)}% "
                  f"| {r['views'] or ''} | {r['likes'] or ''} | {r['folder']} |")
    m = summary["median"]
    md += [f"| **median** | {m['length_s']}s | {m['cuts']} | {m['avg_shot_s']}s | {m['words_per_s']} | "
           f"{int((m['speech_share'] or 0) * 100)}% | {m['views'] or ''} | {m['likes'] or ''} | |", "",
           "## Spoken hooks (first 3 s)", ""]
    md += [f"{i + 1}. {r['hook'] or '(no speech)'}" for i, r in enumerate(reels)]
    md += ["", "## Post captions", ""]
    md += [f"{i + 1}. {r['caption'].splitlines()[0] if r['caption'] else ''}" for i, r in enumerate(reels)]
    md += ["", "Look at overview.jpg (a row per reel) and each reel's sheet.jpg (a frame per cut) for the visual style."]
    open(os.path.join(base, "report.md"), "w").write("\n".join(md) + "\n")
    print(f"\nmedian: {m['length_s']}s long, a cut every {m['avg_shot_s']}s, {m['words_per_s']} words/s")
    print(f"report.md, summary.json, overview.jpg in {base}")
    return base


def main(args):
    if not args or args[0] in ("-h", "--help"):
        print(__doc__); return
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    skip = {i + 1 for i, a in enumerate(args) if a in ("--client", "-n", "--name", "--max-len")}
    pos = [a for i, a in enumerate(args) if i not in skip and a not in ("--client", "-n", "--name", "--max-len")]
    client = None
    if "--client" in args:
        from .organize import client_dir
        client = client_dir(opt("--client", None))
    research(pos, client, int(opt("-n", 8)), opt("--name", None), float(opt("--max-len", 180)))
