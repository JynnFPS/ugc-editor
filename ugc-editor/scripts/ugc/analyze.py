"""ugc analyze --summary [--days 30]: small JSON for the in-chat analytics card (what /analyze shows).
ugc analyze [--port 8766] [--no-open] [--json]: the full Analyze page in a browser (only when asked for).

Everything the performance database knows, on one page: your Instagram and TikTok posts (views, likes,
comments, shares, saves), what works (platform, hook type, length, pace, day and hour posted, campaign,
music), top and bottom posts, trial-reel winners. Drop a payment sheet (CSV or Excel) on the page to see
base pay vs bonuses: by campaign, by month, per video, and per 1,000 views where a video's link matches a
post. Sheets are kept in ~/.ugc-editor/payments/ (yours only). "Sync now" pulls fresh numbers; automatic
daily sync can be turned on or off there too. Runs on this computer only (127.0.0.1); stop with Ctrl-C.
--json prints the same data (for Claude to summarise) instead of opening the page.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, perf

PAY_DIR = os.path.join(config.USER_DIR, "payments")


# ------------------------------------------------------------------ posts
def posts():
    c = perf.db()
    q = ("select p.url, coalesce(p.platform, 'instagram'), p.account, coalesce(e.client, p.client), p.posted, p.views, "
         "p.likes, p.comments, p.shares, p.saves, p.length, p.caption, e.hook, e.kind, e.trial_group, e.wps, e.music, "
         "e.name from posts p left join exports e on e.file = p.export_file")
    keys = ["url", "platform", "account", "campaign", "posted", "views", "likes", "comments", "shares", "saves",
            "length", "caption", "hook", "kind", "group", "wps", "music", "edit"]
    out = []
    for r in c.execute(q):
        d = dict(zip(keys, r))
        d["hook_type"] = perf._hook_kind(d["hook"]) if d["edit"] else None
        if d["campaign"] == perf.ME:
            d["campaign"] = None
        if d["posted"]:
            t = dt.datetime.fromtimestamp(d["posted"])
            d["date"], d["dow"], d["hour"] = t.date().isoformat(), t.strftime("%a"), t.hour
        eng = sum(x or 0 for x in (d["likes"], d["comments"], d["shares"], d["saves"]))
        d["eng_rate"] = round(eng / d["views"], 4) if d["views"] else None
        out.append(d)
    c.close()
    return out


# ------------------------------------------------------------------ payments
COLS = {
    "date": r"date|paid on|pay date|month|week|period",
    "campaign": r"campaign|client|brand|company|project|app",
    "video": r"video|link|url|post|content|deliverable|tiktok|reel|asset",
    "base": r"base|flat|fee|retainer|per video",
    "bonus": r"bonus|incentive|performance|milestone|cpm|tip",
    "total": r"total|amount|payout|paid|earning|payment|net|gross",
    "views": r"views|plays",
    "type": r"^type$|category|kind|description|memo|item|reason",
}


def _money(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("$", "").replace("USD", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    try:
        x = float(s.strip("()"))
    except ValueError:
        return None
    return -x if neg else x


DATE_FMTS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y",
             "%b %d %Y", "%b %Y", "%B %Y", "%Y-%m")


def _date(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return (v.date() if isinstance(v, dt.datetime) else v).isoformat()
    s = str(v or "").strip()
    for cand in dict.fromkeys((s, s[:10], s.split(" ")[0], s.split("T")[0])):
        for f in DATE_FMTS:
            try:
                return dt.datetime.strptime(cand, f).date().isoformat()
            except ValueError:
                continue
    return None


def _table(path):
    """[[cell]] rows from a CSV or Excel sheet (first sheet with data)."""
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True) if any(x not in (None, "") for x in r)]
            if len(rows) > 1:
                return rows
        return []
    raw = open(path, "rb").read().decode("utf-8-sig", "replace")
    return [r for r in csv.reader(io.StringIO(raw)) if any(x.strip() for x in r)]


def _mapping(header):
    m = {}
    for i, h in enumerate(header):
        h = str(h or "").strip().lower()
        for k, rx in COLS.items():
            if k not in m and re.search(rx, h):
                m[k] = i
                break
    return m


def parse(path):
    rows = _table(path)
    if not rows:
        return {"file": os.path.basename(path), "rows": [], "mapping": {}, "error": "empty sheet"}
    hi = next((i for i, r in enumerate(rows[:10]) if len(_mapping(r)) >= 2), 0)   # header may not be row 1
    header, body = rows[hi], rows[hi + 1:]
    m = _mapping(header)
    out = []
    for r in body:
        g = lambda k: r[m[k]] if k in m and m[k] < len(r) else None
        base, bonus, total = _money(g("base")), _money(g("bonus")), _money(g("total"))
        typ = str(g("type") or "").lower()
        if base is None and bonus is None and total is not None:      # one amount column + a type/description
            if re.search(r"bonus|incentive|milestone|performance|cpm|tip", typ):
                bonus = total
            else:
                base = total
        if base is None and bonus is None:
            continue
        out.append({"date": _date(g("date")), "campaign": str(g("campaign") or "").strip() or None,
                    "video": str(g("video") or "").strip() or None, "base": base or 0.0, "bonus": bonus or 0.0,
                    "views": _money(g("views")), "note": typ or None})
    names = {k: str(header[i]) for k, i in m.items()}
    return {"file": os.path.basename(path), "rows": out, "mapping": names,
            "error": None if out else "couldn't find amount columns (base / bonus / amount)"}


def payments():
    if not os.path.isdir(PAY_DIR):
        return []
    sheets = []
    for f in sorted(os.listdir(PAY_DIR)):
        if f.lower().endswith((".csv", ".xlsx", ".xlsm")):
            try:
                sheets.append(parse(os.path.join(PAY_DIR, f)))
            except Exception as e:
                sheets.append({"file": f, "rows": [], "mapping": {}, "error": f"{type(e).__name__}: {e}"})
    return sheets


def _norm_url(u):
    m = re.search(r"(?:reel|p|video)/([\w-]+)", u or "")
    return m.group(1) if m else None


def earnings(sheets, ps):
    by_id = {_norm_url(p["url"]): p for p in ps if _norm_url(p["url"])}
    rows = [dict(r, sheet=s["file"]) for s in sheets for r in s["rows"]]
    for r in rows:
        p = by_id.get(_norm_url(r["video"])) if r["video"] else None
        if p:
            r["post_views"] = p["views"]; r["post_url"] = p["url"]; r["campaign"] = r["campaign"] or p["campaign"]
        v = r.get("post_views") or r.get("views")
        r["per_1k"] = round((r["base"] + r["bonus"]) / v * 1000, 2) if v else None
    tot_b, tot_x = sum(r["base"] for r in rows), sum(r["bonus"] for r in rows)
    camp, month = {}, {}
    for r in rows:
        k = r["campaign"] or "(no campaign)"
        c = camp.setdefault(k, {"campaign": k, "base": 0.0, "bonus": 0.0, "videos": set(), "rows": 0})
        c["base"] += r["base"]; c["bonus"] += r["bonus"]; c["rows"] += 1
        if r["video"]:
            c["videos"].add(r["video"])
        mo = (r["date"] or "")[:7] or "(no date)"
        mm = month.setdefault(mo, {"month": mo, "base": 0.0, "bonus": 0.0})
        mm["base"] += r["base"]; mm["bonus"] += r["bonus"]
    camps = []
    for c in camp.values():
        n = len(c["videos"]) or c["rows"]
        camps.append({"campaign": c["campaign"], "base": round(c["base"], 2), "bonus": round(c["bonus"], 2),
                      "total": round(c["base"] + c["bonus"], 2), "videos": n,
                      "per_video": round((c["base"] + c["bonus"]) / n, 2) if n else None,
                      "bonus_share": round(c["bonus"] / (c["base"] + c["bonus"]), 3) if c["base"] + c["bonus"] else 0})
    camps.sort(key=lambda c: -c["total"])
    return {"total": round(tot_b + tot_x, 2), "base": round(tot_b, 2), "bonus": round(tot_x, 2),
            "bonus_share": round(tot_x / (tot_b + tot_x), 3) if tot_b + tot_x else 0,
            "campaigns": camps, "months": [dict(m, base=round(m["base"], 2), bonus=round(m["bonus"], 2))
                                           for m in sorted(month.values(), key=lambda m: m["month"])],
            "rows": sorted(rows, key=lambda r: r["date"] or "", reverse=True),
            "sheets": [{"file": s["file"], "rows": len(s["rows"]), "mapping": s["mapping"], "error": s["error"]}
                       for s in sheets]}


# ------------------------------------------------------------------ page data
STATE = {"syncing": False, "log": ""}


def data():
    ps = posts()
    last = os.path.join(config.USER_DIR, "perf-last-sync")
    accts = {cl: [f"{pl} {a}" for pl, a in perf.accounts(cl)] for cl in perf.all_clients()}
    return {"posts": ps, "earnings": earnings(payments(), ps), "accounts": accts,
            "last_sync": open(last).read().strip() if os.path.exists(last) else None,
            "auto": os.path.exists(perf.PLIST), "syncing": STATE["syncing"], "sync_log": STATE["log"][-2000:]}


def _sync_thread():
    import contextlib
    STATE["syncing"] = True; buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            perf.sync()
    except BaseException as e:                                 # SystemExit included: show it on the page
        buf.write(f"\n{e}")
    STATE["log"] = buf.getvalue(); STATE["syncing"] = False


PAGE = os.path.join(os.path.dirname(__file__), "analyze.html")


def serve(port, open_browser=True):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            if self.path == "/data":
                return self._send(200, json.dumps(data(), default=list))
            if self.path in ("/", "/index.html"):
                return self._send(200, open(PAGE, encoding="utf-8").read(), "text/html; charset=utf-8")
            self._send(404, "{}")

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(n) if n else b""
            if self.path == "/upload":
                name = os.path.basename(self.headers.get("X-Filename", "sheet.csv"))
                if not name.lower().endswith((".csv", ".xlsx", ".xlsm")) or n > 20_000_000:
                    return self._send(400, json.dumps({"error": "CSV or Excel (.xlsx) only"}))
                os.makedirs(PAY_DIR, exist_ok=True)
                open(os.path.join(PAY_DIR, name), "wb").write(body)
                return self._send(200, json.dumps(parse(os.path.join(PAY_DIR, name)), default=list))
            if self.path == "/remove-sheet":
                name = os.path.basename(json.loads(body or b"{}").get("file", ""))
                p = os.path.join(PAY_DIR, name)
                if name and os.path.exists(p):
                    os.remove(p)
                return self._send(200, "{}")
            if self.path == "/sync":
                if not STATE["syncing"]:
                    threading.Thread(target=_sync_thread, daemon=True).start()
                return self._send(200, "{}")
            if self.path == "/auto":
                on = json.loads(body or b"{}").get("on")
                import contextlib
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        perf.auto(["daily", "10:00"] if on else ["off"])
                except SystemExit as e:
                    return self._send(500, json.dumps({"error": str(e)}))
                return self._send(200, json.dumps({"msg": buf.getvalue().strip()}))
            self._send(404, "{}")

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"Analyze page: {url}  (Ctrl-C to stop)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def summary(days=30):
    """Small numbers for the in-chat card: per platform, top 5 posts, earnings totals."""
    import statistics as st
    ps = posts()
    if days:
        since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
        recent = [p for p in ps if (p.get("date") or "") >= since]
        ps = recent if len(recent) >= 3 else ps                  # too few recent posts: use all
    med = lambda xs: (st.median(x for x in xs if x is not None) if any(x is not None for x in xs) else None)
    plat = {}
    for pl in ("instagram", "tiktok"):
        q = [p for p in ps if p["platform"] == pl]
        if q:
            plat[pl] = {"posts": len(q), "views": sum(p["views"] or 0 for p in q),
                        "median_views": round(med([p["views"] for p in q]) or 0),
                        "engagement": round(med([p["eng_rate"] for p in q]) or 0, 4)}
    top = sorted(ps, key=lambda p: -(p["views"] or 0))[:5]
    e = earnings(payments(), posts())
    last = os.path.join(config.USER_DIR, "perf-last-sync")
    dates = sorted(p["date"] for p in ps if p.get("date"))
    return {"from": dates[0] if dates else None, "to": dates[-1] if dates else None, "platforms": plat,
            "top": [{"views": p["views"], "platform": p["platform"], "date": p.get("date"),
                     "title": (p["hook"] or (p["caption"] or "").split("#")[0]).strip()[:60], "url": p["url"]} for p in top],
            "earnings": {k: e[k] for k in ("total", "base", "bonus", "bonus_share")} if e["total"] else None,
            "last_sync": open(last).read().strip() if os.path.exists(last) else None}


def main(args):
    if "--summary" in args:
        days = int(args[args.index("--days") + 1]) if "--days" in args else 30
        print(json.dumps(summary(days), indent=1)); return
    if "--json" in args:
        d = data(); e = d["earnings"]
        d["earnings"] = {k: v for k, v in e.items() if k != "rows"}
        print(json.dumps(d, indent=1, default=list)); return
    port = int(args[args.index("--port") + 1]) if "--port" in args else 8766
    serve(port, "--no-open" not in args)
