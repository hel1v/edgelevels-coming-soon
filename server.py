"""Edge Levels coming-soon server: static files + a small visit counter.

Serves ./public and stores the visit count in /data/visits.json (Railway volume).
Env vars:
  PORT            port to listen on (Railway sets it)
  COUNTER_DIR     folder for visits.json (default /data)
  COUNTER_PUBLIC  "0" hides the counter on the page; the count keeps running
"""
import json
import os
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(BASE, "public")
DATA_DIR = os.environ.get("COUNTER_DIR", "/data")
if not (os.path.isdir(DATA_DIR) and os.access(DATA_DIR, os.W_OK)):
    print(f"WARNING: {DATA_DIR} is not a writable volume; the visit count will reset on every deploy.", flush=True)
    DATA_DIR = BASE
COUNT_FILE = os.path.join(DATA_DIR, "visits.json")
PUBLIC = os.environ.get("COUNTER_PUBLIC", "1") != "0"
COOLDOWN = 30 * 60  # one increment per IP every 30 min

lock = threading.Lock()
recent = {}


def load_count():
    try:
        with open(COUNT_FILE) as f:
            return int(json.load(f).get("count", 0))
    except (OSError, ValueError):
        return 0


count = load_count()


def save_count(n):
    tmp = COUNT_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"count": n}, f)
    os.replace(tmp, COUNT_FILE)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html") or path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def client_ip(self):
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[0].strip() or self.client_address[0]

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/visits":
            return self.send_json(200, {"count": count, "public": PUBLIC})
        if path.startswith("/api/"):
            return self.send_json(404, {"error": "not found"})
        if not os.path.isfile(self.translate_path(path)):
            self.path = "/index.html"
        return super().do_GET()

    def do_HEAD(self):
        path = self.path.split("?", 1)[0]
        if not os.path.isfile(self.translate_path(path)):
            self.path = "/index.html"
        return super().do_HEAD()

    def do_POST(self):
        global count
        if self.path.split("?", 1)[0] != "/api/visits":
            return self.send_json(404, {"error": "not found"})
        length = min(int(self.headers.get("Content-Length") or 0), 1024)
        if length:
            self.rfile.read(length)
        ip, now = self.client_ip(), time.time()
        with lock:
            if now - recent.get(ip, 0) > COOLDOWN:
                recent[ip] = now
                count += 1
                try:
                    save_count(count)
                except OSError as e:
                    print(f"Could not save visit count: {e}", flush=True)
                if len(recent) > 20000:
                    cutoff = now - COOLDOWN
                    for k in [k for k, t in recent.items() if t < cutoff]:
                        del recent[k]
            current = count
        return self.send_json(200, {"count": current, "public": PUBLIC})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Edge Levels on :{port} — counter file {COUNT_FILE} — public={PUBLIC}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
