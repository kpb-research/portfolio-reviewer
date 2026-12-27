"""Loopback-only reviewer. Strict routes and fresh, no-cache runs."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import queue
import re
import subprocess
import threading
from urllib.parse import urlsplit
from zipfile import BadZipFile

from .catalog import EXERCISES as LANES, STAGES, validate
from .core import (LIMIT, PYTHON, ROOT, SOURCES, Refused, build_id, clean_env, decode,
                   pretty, read, require, runtime, sha)
from .pins import verify_sources, historical_pins
from .runner import BRIDGES, reopen, run

LOCAL_APPS = {
    "outcome": ["index.html", "style.css", "kernel.js", "review.js"],
    "studio": ["studio.html", "studio.css", "site.css", "studio.mjs", "model.mjs",
               "snapshot.mjs", "navigation.js", "report.mjs"],
    "receipt": ["field-lab/index.html", "field-lab/style.css"],
}
MIME = {"html": "text/html", "js": "text/javascript", "mjs": "text/javascript",
        "css": "text/css", "svg": "image/svg+xml"}
CSP = ("default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; "
       "script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'")
HANDLED = (ValueError, TypeError, OSError, KeyError, IndexError, RecursionError, BadZipFile)


def end_child(process):
    process.stdin.close()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait(timeout=3)
    process.stdout.close()


@contextmanager
def launchers():
    children = {}
    lock = threading.Lock()

    def open_app(key, proof):
        require(key in LANES, "Unknown public demo")
        if key in STAGES:
            key = "timeline"
        if key in LOCAL_APPS:
            return "/original/" + key + "/" + LOCAL_APPS[key][0]
        with lock:
            if key in children:
                child, link = children[key]
                require(child.poll() is None, "Original demo stopped. Restart the reviewer.")
                return link
            repo = LANES[key]["repo"]
            child = subprocess.Popen([*PYTHON, BRIDGES / "host.py", key, proof[repo]["inventorySha256"]],
                                     cwd=SOURCES / repo, env=clean_env(),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            ready = queue.Queue()
            threading.Thread(target=lambda: ready.put(child.stdout.readline()), daemon=True).start()
            try:
                try:
                    port = ready.get(timeout=8).strip()
                except queue.Empty as exc:
                    raise Refused("Timed out starting original UI") from exc
                require(port.isdigit() and 0 < int(port) < 65536, "Original UI failed to start")
                link = "http://127.0.0.1:" + port.decode() + ("/compare/" if key == "buying" else "/")
                children[key] = child, link
                return link
            finally:
                if key not in children:
                    end_child(child)

    try:
        yield open_app
    finally:
        with lock:
            for child, _ in children.values():
                end_child(child)


class Handler(BaseHTTPRequestHandler):
    server_version = "KPB"
    sys_version = ""
    timeout = 15

    def log_message(self, *args):
        pass  # No inputs in logs.

    def respond(self, data, kind="application/json", status=200, location=None, request=None):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if request is not None:
            key = self.headers.get("X-Review-Request", "")
            if re.fullmatch("[a-f0-9-]{36}", key):
                self.send_header("X-Review-Request", key)
            self.send_header("X-Request-SHA256", sha(request))
            self.send_header("X-Result-SHA256", sha(data))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)

    def error(self, message, status=400):
        self.respond(pretty({"error": message}), status=status)

    def local(self):
        host = self.server.authority
        if (self.headers.get_all("Host") != [host]
                or self.command == "POST" and self.headers.get_all("Origin") != ["http://" + host]):
            self.error("Use the printed loopback address.", 403)
            return False
        return True

    def serve_file(self, path):
        kind = MIME[path.suffix[1:]]
        self.respond(read(path), kind)

    def do_GET(self):
        if not self.local():
            return
        try:
            build_id()
            path = urlsplit(self.path).path
            if path in ("/", "/app.js", "/display.js", "/styles.css", "/mark.svg"):
                return self.serve_file(ROOT / "web" / (path[1:] or "index.html"))
            if path == "/favicon.ico":
                return self.respond(b"", status=204)
            sources = verify_sources()
            if path == "/api/catalog":
                payload = dict(lanes=[dict(key=k, **v) for k, v in LANES.items()],
                               sources=sources, historicalOutcome=historical_pins()["outcome-os-a-reviewer"], runtime=runtime(), harness=build_id())
                return self.respond(json.dumps(payload, ensure_ascii=False).encode())
            launch = re.fullmatch(r"/launch/([a-z]+)", path)
            if launch and launch[1] in LANES:
                return self.respond(b"", status=303, location=self.server.launch(launch[1], sources))
            original = re.fullmatch(r"/original/([a-z]+)/(.+)", path)
            if original and original[2] in LOCAL_APPS.get(original[1], []):
                return self.serve_file(SOURCES / LANES[original[1]]["repo"] / original[2])
            doc = re.fullmatch(r"/source/([a-z-]+)/(.+)", path)
            if doc and doc[1] in sources:
                allowed = {"README.md", "SHA256SUMS"}
                for info in LANES.values():
                    if info["repo"] == doc[1]:
                        allowed.update((info["entry"], info["manifest"]))
                if doc[1] == "portfolio-reviewer":
                    allowed = {"README.md", "RELEASE.json", "contracts/main.txt"}
                if doc[1] == "showcase":
                    allowed = {"README.md", "REVIEW.md", "ENGINEERING-STATUS.md"}
                if doc[2] in allowed:
                    return self.respond(read(SOURCES / doc[1] / doc[2]), "text/plain")
            self.error("No such local resource.", 404)
        except HANDLED as exc:
            self.error(str(exc), 409)

    def do_POST(self):
        if not self.local():
            return
        imported = re.fullmatch(r"/api/inputs/([a-z]+)", self.path)
        if not imported and self.path not in ("/api/run", "/api/reopen"):
            return self.error("Unknown operation.", 404)
        if self.headers.get_content_type() != "application/json":
            return self.error("Expected JSON.", 415)
        try:
            sizes = self.headers.get_all("Content-Length", [])
            require(len(sizes) == 1 and sizes[0].isdigit() and "Transfer-Encoding" not in self.headers,
                    "Invalid content length")
            size = int(sizes[0])
            require(0 < size <= (LIMIT if self.path == "/api/reopen" else 16384), "Invalid input size.")
            raw = self.rfile.read(size)
            require(size == len(raw), "Incomplete request.")
            if imported:
                draft = decode(raw)
                validate(imported[1], draft)
                return self.respond(pretty({"lane": imported[1], "inputs": draft}), request=raw)
            if not self.server.slots.acquire(blocking=False):
                return self.error("The local runner is busy. Wait for a run to finish.", 429)
            try:
                if self.path == "/api/reopen":
                    packet = reopen(raw)
                else:
                    body = decode(raw)
                    require(type(body) is dict and set(body) == {"lane", "inputs"}, "Bad request shape.")
                    packet = run(body["lane"], body["inputs"])
                response = pretty(packet)
            finally:
                # A client can reopen a completed result as soon as it receives the last byte.
                # Reserve slots for computation only, never for delivering its response.
                self.server.slots.release()
            self.respond(response, request=raw)
        except Refused as exc:
            self.error(str(exc).split("Traceback")[0][:240] or "Invalid evidence or input.", 422)
        except HANDLED:
            self.error("The run could not be verified. Check the inputs and original file.", 422)


def serve(port):
    require(0 <= port <= 65535, "Invalid port")
    runtime()
    verify_sources()
    with launchers() as launch, ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.authority = "127.0.0.1:" + str(server.server_port)
        server.launch = launch
        server.slots = threading.BoundedSemaphore(2)
        print("http://" + server.authority + "/", flush=True)
        print("Local synthetic review only. Ctrl+C stops the index and original demos.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
