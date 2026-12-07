"""The editor's own browser (Playwright, Chromium) with a persistent profile in ~/.ugc-editor/browser.

  ugc browser login <url>                     opens a window: YOU sign in (Pinterest, Instagram ...), then close it.
                                              The editor never types passwords; it only reuses the saved session.
  ugc browser shot <url> [-o file.png] [--full]
  ugc browser images <url> [--to DIR] [-n 30] [--min 400]   save the big images on a page (scrolls to load more)
"""
import os
import re
import sys
import time
import urllib.parse

PROFILE = os.path.expanduser("~/.ugc-editor/browser")


def _ensure_browser():
    import subprocess
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        if os.path.exists(p.chromium.executable_path):
            return
    print("installing Playwright's Chromium (one-time download, ~150 MB)...")
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)


def context(p, headless=True):
    os.makedirs(PROFILE, exist_ok=True)
    return p.chromium.launch_persistent_context(
        PROFILE, headless=headless, viewport={"width": 1280, "height": 1600}, device_scale_factor=2,
        user_agent=None, accept_downloads=False)


def export_cookies(domain, path):
    """Write the profile's cookies for `domain` as a Netscape cookies.txt (for yt-dlp). Returns count."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = context(p)
        cs = [c for c in ctx.cookies() if c["domain"].lstrip(".").endswith(domain)]
        ctx.close()
    with open(path, "w") as f:
        f.write("# Netscape HTTP Cookie File\n")
        for c in cs:
            f.write("\t".join([c["domain"], "TRUE" if c["domain"].startswith(".") else "FALSE", c["path"],
                               "TRUE" if c["secure"] else "FALSE", str(int(c["expires"]) if c["expires"] > 0 else 0),
                               c["name"], c["value"]]) + "\n")
    os.chmod(path, 0o600)
    return len(cs)


def login(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = context(p, headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url)
        print("Sign in in the browser window, then close the window. The session is saved for the editor.")
        while ctx.pages:
            time.sleep(0.5)
        ctx.close()
    print(f"saved session in {PROFILE}")


def shot(url, out, full=False):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = context(p); page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(2500)
        page.screenshot(path=out, full_page=full)
        ctx.close()
    print(f"screenshot -> {out}")


def _best_src(img):
    srcset = img.get("srcset") or ""
    best, bw = img.get("src"), 0
    for part in srcset.split(","):
        bits = part.strip().split()
        if len(bits) == 2 and bits[1].endswith(("w", "x")):
            w = float(bits[1][:-1]) * (1000 if bits[1].endswith("x") else 1)
            if w > bw:
                best, bw = bits[0], w
    if best and "pinimg.com" in best:                       # Pinterest: ask for the large rendition
        best = re.sub(r"/\d+x(\d+)?/", "/736x/", best)
    return best


def images(url, to, n=30, min_px=400):
    from playwright.sync_api import sync_playwright
    os.makedirs(to, exist_ok=True)
    seen, saved = set(), 0
    with sync_playwright() as p:
        ctx = context(p); page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(2500)
        for _ in range(40):
            imgs = page.eval_on_selector_all("img", """els => els.map(e => ({src: e.currentSrc || e.src,
                srcset: e.getAttribute('srcset'), w: e.naturalWidth, h: e.naturalHeight}))""")
            for im in imgs:
                if saved >= n:
                    break
                src = _best_src(im)
                if not src or src in seen or src.startswith("data:") or max(im["w"], im["h"]) < min_px / 3:
                    continue
                seen.add(src)
                r = ctx.request.get(src)
                if not r.ok:
                    continue
                ext = os.path.splitext(urllib.parse.urlparse(src).path)[1] or ".jpg"
                path = os.path.join(to, f"{saved + 1:03d}{ext}")
                open(path, "wb").write(r.body())
                from PIL import Image
                try:
                    w, h = Image.open(path).size
                except Exception:
                    os.remove(path); continue
                if max(w, h) < min_px:
                    os.remove(path); continue
                saved += 1
            if saved >= n:
                break
            page.mouse.wheel(0, 2500); page.wait_for_timeout(1200)
        ctx.close()
    print(f"saved {saved} images -> {to}")


def main(args):
    if not args or args[0] not in ("login", "shot", "images") or len(args) < 2:
        print(__doc__); return
    _ensure_browser()
    cmd, url = args[0], args[1]
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    if cmd == "login":
        login(url)
    elif cmd == "shot":
        shot(url, os.path.abspath(opt("-o", "shot.png")), "--full" in args)
    else:
        images(url, os.path.abspath(os.path.expanduser(opt("--to", "images"))), int(opt("-n", 30)), int(opt("--min", 400)))
