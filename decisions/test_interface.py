"""Check that a portable copy serves the complete local UI from its own directory."""
from http.client import HTTPConnection
from html.parser import HTMLParser
import json
from pathlib import Path
import threading
import unittest

if __package__:
    from .serve import server
else:
    from serve import server


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.routes = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.routes[attrs["href"]] = "text/css"
        if tag == "script":
            self.routes[attrs["src"]] = "text/javascript"


class ReviewerInterface(unittest.TestCase):
    def test_portable_assets_and_local_scope(self):
        with server() as app:
            thread = threading.Thread(target=app.serve_forever, daemon=True)
            thread.start()

            def read(route, mime=None):
                connection = HTTPConnection(*app.server_address, timeout=3)
                try:
                    connection.request("GET", route)
                    reply = connection.getresponse()
                    self.assertEqual(reply.status, 200 if mime else 404, route)
                    body = reply.read()
                    if mime:
                        self.assertEqual(reply.headers.get_content_type(), mime)
                        self.assertEqual(reply.getheader("Cache-Control"), "no-store")
                        file = Path(__file__).with_name(route.lstrip("/") or "index.html")
                        self.assertEqual(body, file.read_bytes())
                    return body
                finally:
                    connection.close()

            try:
                html = Assets()
                html.feed(read("/", "text/html").decode("utf-8"))
                self.assertEqual(set(html.routes.values()), {"text/css", "text/javascript"})
                for route, mime in html.routes.items():
                    read(route, mime)
                samples = json.loads(read("/examples.json", "application/json"))
                self.assertEqual(set(samples), set("BCDE"))
                self.assertTrue(all(samples.values()))
                for route in ("/engine.py", "/evaluate", "/../README.md"):
                    self.assertEqual(read(route), b"")
            finally:
                app.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
