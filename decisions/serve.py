"""Loopback-only static application and stateless worksheet evaluation."""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re

if __package__:
    from .engine import execute, MAX_BYTES
else:
    from engine import execute, MAX_BYTES

ROOT = Path(__file__).resolve().parent
FILES = {
    "/": ("index.html", "text/html"),
    "/cases.css": ("cases.css", "text/css"),
    "/cases.js": ("cases.js", "text/javascript"),
    "/examples.json": ("examples.json", "application/json"),
}


class Request(BaseHTTPRequestHandler):
    server_version = "DecisionCases"
    sys_version = ""

    def log_message(self, *args):
        pass  # No case or request logging.

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def respond(self, code, body=b"", mime="text/plain"):
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self.respond(code)

    def allowed(self, write=False):
        host = f"127.0.0.1:{self.server.server_port}"
        origins = self.headers.get_all("Origin", [])
        return (self.headers.get_all("Host") == [host]
                and (origins == ["http://" + host] or (not write and not origins))
                and (not write or self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin")
                and "Transfer-Encoding" not in self.headers and "Content-Encoding" not in self.headers)

    def do_GET(self):
        if not self.allowed():
            return self.respond(403)
        if self.path not in FILES:
            return self.respond(404)
        file, mime = FILES[self.path]
        self.respond(200, (ROOT / file).read_bytes(), mime)

    do_HEAD = do_GET

    def do_POST(self):
        if not self.allowed(write=True):
            return self.respond(403)
        if self.path != "/evaluate":
            return self.respond(404)
        if self.headers.get_all("Content-Type") != ["application/json"]:
            return self.respond(415)
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch("[0-9]{1,8}", lengths[0]):
            return self.respond(411)
        size = int(lengths[0])
        if size > MAX_BYTES:
            return self.respond(413)
        raw = self.rfile.read(size)
        if len(raw) != size:
            return self.respond(400)
        self.respond(*execute(raw), "application/json")


def server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Request)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    with server(parser.parse_args().port) as app:
        print(f"http://127.0.0.1:{app.server_port}/", flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
