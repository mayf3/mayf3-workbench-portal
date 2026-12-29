"""Read-only loopback view. Serve exactly three assets, never the workspace."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .catalog import dump, read
from .workspace import ROOT, snapshot

ASSETS = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
}


def make_server(root, port):
    snapshot(root)

    class Portal(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            try:
                port = self.server.server_port
                if self.headers.get("Host") not in (
                    f"127.0.0.1:{port}",
                    f"localhost:{port}",
                ):
                    return self.send_error(400)
                path = urlsplit(self.path).path
                if path in ASSETS:
                    name, kind = ASSETS[path]
                    blob = read(ROOT / "web" / name)
                elif path in ("/api/registry", "/api/portal"):
                    data = snapshot(root)
                    if path == "/api/registry":
                        data.pop("coverage")
                    blob = dump(data)
                    kind = "application/json"
                else:
                    return self.send_error(404)
            except (OSError, ValueError):
                return self.send_error(503, "Catalog unavailable")
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(blob)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(blob)

    return ThreadingHTTPServer(("127.0.0.1", port), Portal)


def serve(root, port):
    with make_server(root, port) as server:
        print(f"Workbench Portal  http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
