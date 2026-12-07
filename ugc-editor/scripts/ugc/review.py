"""ugc review [--day YYYY-MM-DD] [--port 8765]: a review page for a day's finished edits, in your browser.

Every campaign's finished edits of the day, playable side by side. Mark each one Approved or Needs changes and
type a note; it saves the moment you click, to <Campaign>/finished/<day>/review.json (and the page reloads it).
`ugc review --notes` prints every note left for the day, for Claude to act on. Runs on this computer only
(127.0.0.1); stop it with Ctrl-C.
"""
import datetime as dt
import html
import json
import os
import re
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from . import today

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Review {day}</title><style>
body{{margin:0;background:#111;color:#eee;font:15px -apple-system,system-ui,sans-serif}}
header{{padding:18px 24px;border-bottom:1px solid #222;display:flex;gap:16px;align-items:baseline}}
h1{{font-size:20px;margin:0}} .sum{{color:#999}}
h2{{font-size:16px;margin:24px 24px 8px;color:#ccc}}
.row{{display:flex;gap:18px;padding:0 24px 8px;overflow-x:auto}}
.card{{background:#1b1b1b;border:1px solid #2a2a2a;border-radius:12px;padding:10px;width:290px;flex:none}}
.card.approved{{border-color:#2e7d32}} .card.changes{{border-color:#c62828}}
video{{width:270px;height:480px;background:#000;border-radius:8px;display:block}}
.name{{font-size:13px;margin:8px 0;word-break:break-all;color:#bbb}}
.btns{{display:flex;gap:8px}} button{{flex:1;padding:8px;border-radius:8px;border:0;font-weight:600;cursor:pointer}}
.ok{{background:#2e7d32;color:#fff}} .no{{background:#c62828;color:#fff}}
textarea{{width:100%;box-sizing:border-box;margin-top:8px;background:#111;color:#eee;border:1px solid #333;
border-radius:8px;padding:6px;min-height:54px;font:13px inherit}} .st{{font-size:12px;color:#999;margin-top:4px}}
</style></head><body><header><h1>Today's edits: {day}</h1><span class="sum" id="sum"></span></header>{body}
<script>
async function save(id, status) {{
  const c = document.getElementById(id), note = c.querySelector('textarea').value;
  if (status === null) status = c.dataset.status || '';
  const r = await fetch('/save', {{method:'POST', body: JSON.stringify({{id, status, note}})}});
  if (r.ok) {{ c.dataset.status = status; c.className = 'card ' + status;
    c.querySelector('.st').textContent = status ? (status === 'approved' ? 'Approved' : 'Needs changes') + ' - saved' : 'Note saved'; tally(); }}
}}
function tally() {{
  const cs = [...document.querySelectorAll('.card')];
  document.getElementById('sum').textContent = cs.length + ' edits, ' + cs.filter(c => c.dataset.status === 'approved').length +
    ' approved, ' + cs.filter(c => c.dataset.status === 'changes').length + ' need changes';
}}
tally();
</script></body></html>"""


def items(day):
    out = []
    for i, (camp, path) in enumerate(today.sources(day)):
        out.append({"id": f"v{i}", "camp": camp, "path": path, "file": os.path.basename(path)})
    return out


def _rev_path(path):
    return os.path.join(os.path.dirname(path), "review.json")


def _load(path):
    p = _rev_path(path)
    return json.load(open(p)) if os.path.exists(p) else {}


def page(day, its):
    body, camp = [], None
    for it in its:
        if it["camp"] != camp:
            if camp is not None:
                body.append("</div>")
            camp = it["camp"]; body.append(f"<h2>{html.escape(camp)}</h2><div class='row'>")
        r = _load(it["path"]).get(it["file"], {})
        st, note = r.get("status", ""), r.get("note", "")
        body.append(f"""<div class="card {st}" id="{it['id']}" data-status="{st}">
<video src="/v/{it['id']}" controls preload="metadata" playsinline></video>
<div class="name">{html.escape(it['file'])}</div>
<div class="btns"><button class="ok" onclick="save('{it['id']}','approved')">Approve</button>
<button class="no" onclick="save('{it['id']}','changes')">Needs changes</button></div>
<textarea placeholder="Note (what to change)" onblur="save('{it['id']}',null)">{html.escape(note)}</textarea>
<div class="st">{ {'approved': 'Approved', 'changes': 'Needs changes'}.get(st, '') }</div></div>""")
    if camp is not None:
        body.append("</div>")
    if not its:
        body.append("<p style='padding:24px'>No finished edits for this day yet.</p>")
    return PAGE.format(day=day, body="".join(body))


def serve(day, port, open_browser=True):
    its = items(day); by_id = {it["id"]: it for it in its}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                b = page(day, items(day)).encode()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            m = re.match(r"/v/(\w+)$", unquote(self.path))
            if not m or m.group(1) not in by_id:
                self.send_error(404); return
            p = by_id[m.group(1)]["path"]; size = os.path.getsize(p)
            a, b = 0, size - 1
            rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if rng:                                          # Safari needs byte ranges to play video
                a = int(rng.group(1) or 0); b = int(rng.group(2)) if rng.group(2) else size - 1
                self.send_response(206); self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", "video/mp4" if p.lower().endswith(".mp4") else "video/quicktime")
            self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(b - a + 1)); self.end_headers()
            with open(p, "rb") as f:
                f.seek(a); left = b - a + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                    left -= len(chunk)

        def do_POST(self):
            if self.path != "/save":
                self.send_error(404); return
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            it = by_id.get(d.get("id"))
            if not it or d.get("status") not in ("", "approved", "changes"):
                self.send_error(400); return
            r = _load(it["path"])
            r[it["file"]] = {"status": d["status"], "note": str(d.get("note", ""))[:4000],
                             "at": dt.datetime.now().isoformat(timespec="seconds")}
            json.dump(r, open(_rev_path(it["path"]), "w"), indent=1)
            self.send_response(204); self.end_headers()

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"review page for {day}: {url}  ({len(its)} edits). Ctrl-C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def notes(day):
    n = 0
    for it in items(day):
        r = _load(it["path"]).get(it["file"])
        if r and (r.get("status") or r.get("note")):
            n += 1
            print(f"{it['camp']} / {it['file']}: {r.get('status') or 'no verdict'}" + (f"\n    note: {r['note']}" if r.get("note") else ""))
    unreviewed = [it for it in items(day) if not _load(it["path"]).get(it["file"], {}).get("status")]
    print(f"{n} reviewed; not reviewed yet: " + (", ".join(f"{i['camp']}/{i['file']}" for i in unreviewed) or "none"))


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__); return
    day = args[args.index("--day") + 1] if "--day" in args else dt.date.today().isoformat()
    if "--notes" in args:
        return notes(day)
    serve(day, int(args[args.index("--port") + 1]) if "--port" in args else 8765, "--no-open" not in args)
