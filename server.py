"""Edge Levels web server: serves the static site that build.py writes to ./public.

/levels/eurusd-h4-2026-12-14 is served from public/levels/eurusd-h4-2026-12-14/index.html
without a redirect. Unknown paths get public/404.html with a real 404 status.
Env: PORT (Railway sets it).
     EL_HOOK_SECRET: shared secret that TradingView alerts must send to /api/hook.
     DATA_DIR: where live data (trend.json) is kept. Point it at a Railway volume so it survives deploys.

Live data:
  POST /api/hook   TradingView alert (JSON). {"secret": "...", "type": "trend", "symbol": "EURUSD",
                   "t": <bar close, ms>, "dir": "up|down|range", "score": 0-10,
                   "parts": {"structure": .., "ma": .., "momentum": .., "adx": ..}}
  GET  /api/trend  Public view: every asset's Daily direction; score only for the free assets.
                   The 4-hour values are kept for Pro and are not exposed here.
"""
import datetime as dt
import hmac
import json
import mimetypes
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

mimetypes.add_type("text/yaml", ".yml")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "public")
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
ASSETS = [a.upper() for a in CFG.get("trend_assets", [])]
FREE = {a.upper() for a in CFG.get("trend_free", [])}
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(HERE, "data")
TREND_FILE = os.path.join(DATA_DIR, "trend.json")
LOCK = threading.Lock()
try:
    from zoneinfo import ZoneInfo
    NY = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover
    NY = None


def load_trend():
    try:
        with open(TREND_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"latest": {}, "daily": {}}


def save_trend(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = TREND_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, TREND_FILE)


def is_daily_close(ms):
    """Forex and CFD days end at 17:00 New York time: the 4-hour bar closing then closes the day."""
    if NY is None:
        return False
    t = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).astimezone(NY)
    return t.hour == 17 and t.minute == 0


def public_trend():
    data = load_trend()
    rows = []
    for a in ASSETS:
        snap = data["daily"].get(a) or data["latest"].get(a)
        row = {"symbol": a, "free": a in FREE, "dir": None, "score": None, "t": None}
        if snap:
            row["dir"], row["t"] = snap.get("dir"), snap.get("t")
            if a in FREE:
                row["score"] = snap.get("score")
        rows.append(row)
    pro_t = max((v.get("t") or 0 for v in data["latest"].values()), default=0) or None
    return {"assets": rows, "pro_updated": pro_t}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        path = urlsplit(self.path).path
        if path.endswith((".html", "/", ".yml")) or "." not in path.rsplit("/", 1)[-1] or path.startswith("/admin"):
            self.send_header("Cache-Control", "no-cache")
        elif "?v=" in self.path or path.startswith("/assets/"):
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def resolve(self):
        """Map the request to a file inside ROOT, or None."""
        path = unquote(urlsplit(self.path).path)
        if ".." in path:
            return None
        fs = os.path.join(ROOT, path.lstrip("/"))
        if os.path.isdir(fs):
            fs = os.path.join(fs, "index.html")
        return fs if os.path.isfile(fs) else None

    def send_404(self, head_only=False):
        body = b"Not found"
        page = os.path.join(ROOT, "404.html")
        if os.path.isfile(page):
            with open(page, "rb") as f:
                body = f.read()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def route(self, head_only):
        fs = self.resolve()
        if not fs:
            return self.send_404(head_only)
        query = urlsplit(self.path).query
        self.path = "/" + os.path.relpath(fs, ROOT).replace(os.sep, "/") + ("?" + query if query else "")
        return super().do_HEAD() if head_only else super().do_GET()

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/hook":
            return self.send_json(404, {"ok": False})
        secret = os.environ.get("EL_HOOK_SECRET", "")
        n = int(self.headers.get("Content-Length") or 0)
        if not secret or n <= 0 or n > 16384:
            return self.send_json(403 if not secret else 400, {"ok": False})
        try:
            msg = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self.send_json(400, {"ok": False, "error": "bad json"})
        if not hmac.compare_digest(str(msg.get("secret", "")), secret):
            return self.send_json(403, {"ok": False})
        if msg.get("type") != "trend":
            return self.send_json(400, {"ok": False, "error": "unknown type"})
        sym = str(msg.get("symbol", "")).upper().split(":")[-1]
        if sym not in ASSETS:
            return self.send_json(400, {"ok": False, "error": "unknown symbol"})
        try:
            t = int(float(msg["t"]))
            score = max(0.0, min(10.0, round(float(msg["score"]), 1)))
        except (KeyError, ValueError, TypeError):
            return self.send_json(400, {"ok": False, "error": "t and score are required"})
        d = str(msg.get("dir", "")).lower()
        if d not in ("up", "down", "range"):
            return self.send_json(400, {"ok": False, "error": "dir must be up, down or range"})
        parts = msg.get("parts") if isinstance(msg.get("parts"), dict) else {}
        rec = {"dir": d, "score": score, "t": t,
               "parts": {k: parts[k] for k in list(parts)[:8] if isinstance(parts[k], (int, float, str))}}
        with LOCK:
            data = load_trend()
            data["latest"][sym] = rec
            if is_daily_close(t):
                data["daily"][sym] = rec
            save_trend(data)
        return self.send_json(200, {"ok": True})

    def do_GET(self):
        if urlsplit(self.path).path == "/api/trend":
            return self.send_json(200, public_trend())
        return self.route(False)

    def do_HEAD(self):
        return self.route(True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Edge Levels on :{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
