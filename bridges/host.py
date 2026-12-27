"""One loopback port per original Python UI. No import collisions or HTML rewriting."""
import hashlib
from http.server import HTTPServer
from pathlib import Path
import sys
import threading

root = Path.cwd()
sys.path.insert(0, str(root))
lane = sys.argv[1]

if lane in ("trading", "timeline"):
    from review import Handler, Run, Timeline
elif lane == "funding":
    from preparation.server import Handler
elif lane == "ledger":
    from reviewer import Handler, LocalServer, replay
    replay.saved()
elif lane in ("buyer", "buying"):
    from examples.reviewer_exercise import Handler
elif lane in ("applicant", "sme"):
    from examples.reviewer import Handler
else:
    raise ValueError("Unsupported source server")


def inventory():
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Linked source")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    import json
    raw = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class LocalHandler(Handler):
    timeout = 8

    def allowed(self):
        # A cross-port link from our index is same-site. Only permit the initial
        # document navigation here. All requests still pass parse_request below.
        if (self.command == "GET" and self.path == "/" and
                self.headers.get("Sec-Fetch-Site") == "same-site" and
                self.headers.get("Sec-Fetch-Mode") == "navigate" and
                self.headers.get("Sec-Fetch-Dest") == "document"):
            return True
        return super().allowed()

    def log_message(self, *args):
        pass

    def parse_request(self):
        if not super().parse_request():
            return False
        host = self.server.authority
        if (self.headers.get_all("Host") != [host] or
                self.command == "POST" and self.headers.get_all("Origin") != ["http://" + host]):
            self.send_error(403, "Use the local exercise")
            return False
        if self.command == "POST" and (len(self.headers.get_all("Content-Length", [])) != 1
                                       or "Transfer-Encoding" in self.headers):
            self.send_error(400, "Expected one content length")
            return False
        if inventory() != sys.argv[2]:
            self.send_error(409, "Source changed. Verify the pinned tree and restart.")
            return False
        return True


server_type = LocalServer if lane == "ledger" else HTTPServer
with server_type(("127.0.0.1", 0), LocalHandler) as service:
    service.authority = "127.0.0.1:" + str(service.server_port)
    if lane in ("trading", "timeline"):
        service.run = Run(Timeline(root / "example")) if lane == "timeline" else Run()
    thread = threading.Thread(target=service.serve_forever, daemon=True)
    thread.start()
    print(service.server_port, flush=True)
    # Closing the parent or just its pipe ends this process, including on interruption.
    sys.stdin.buffer.read(1)
    service.shutdown()
    thread.join()
