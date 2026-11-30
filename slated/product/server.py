"""Local server: the timeline page, the JSON API, search, and ask. Listens on this Mac only."""

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from ..errors import LLMError
from ..knowledge import vector_index
from . import api, ask


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def _send(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local(self):
        """Refuse other host names, so a web page cannot reach this server by DNS tricks."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost"):
            return True
        self._send({"error": "unknown host"}, 403)
        return False

    def do_GET(self):
        if not self._local():
            return
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if not (parts.path.startswith("/api/") or parts.path == "/data/timeline.json"):
            return super().do_GET()
        conn = self.app["open"]()
        try:
            data = api.timeline(conn)
            if parts.path in ("/api/timeline", "/data/timeline.json"):
                self._send(data)
            elif parts.path == "/api/health":
                self._send({"ok": True, "ask": self.app["llm"] is not None})
            elif parts.path == "/api/events":
                year = query.get("year", [""])[0]
                self._send([e for e in data["events"] if not year or str(e["year"]) == year])
            elif parts.path == "/api/search":
                vector_index.refresh(conn, self.app["embedder"])
                ids = vector_index.search(conn, self.app["embedder"], query.get("q", [""])[0])
                by_id = {e["id"]: e for e in data["events"]}
                self._send([by_id[i] for i in ids if i in by_id])
            else:
                self._send({"error": "not found"}, 404)
        finally:
            conn.close()

    def do_POST(self):
        if not self._local():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if self.path != "/api/ask" or self.headers.get("Content-Type") != "application/json" \
                or not 0 < length <= 10_000:
            return self._send({"error": "bad request"}, 400)
        try:
            question = json.loads(self.rfile.read(length))["question"].strip()[:500]
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._send({"error": "bad request"}, 400)
        if self.app["llm"] is None:
            return self._send({"error": "ask needs an API key"}, 503)
        conn = self.app["open"]()
        try:
            vector_index.refresh(conn, self.app["embedder"])
            self._send({"claims": ask.ask(conn, self.app["llm"](conn), self.app["embedder"], question)})
        except LLMError as error:
            self._send({"error": str(error)}, 502)
        finally:
            conn.close()

    def log_message(self, *args):
        pass


def make_server(open_db, llm, embedder, directory, port=8000):
    """llm(conn) returns a measured LLM, or llm is None when there is no key."""
    app = {"open": open_db, "llm": llm, "embedder": embedder}
    return ThreadingHTTPServer(("127.0.0.1", port),
                               partial(Handler, app=app, directory=str(directory)))
