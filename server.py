"""Edge Levels web server: serves the static site that build.py writes to ./public.

/levels/eurusd-h4-2026-12-14 is served from public/levels/eurusd-h4-2026-12-14/index.html
without a redirect. Unknown paths get public/404.html with a real 404 status.
Env: PORT (Railway sets it).
"""
import mimetypes
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

mimetypes.add_type("text/yaml", ".yml")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")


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

    def do_GET(self):
        return self.route(False)

    def do_HEAD(self):
        return self.route(True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Edge Levels on :{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
