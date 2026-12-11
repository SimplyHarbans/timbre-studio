"""Loopback-only HTTP demo. A local SQLite file holds the calendar."""
import argparse
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from studio import Desk

desk: Desk
html = Path(__file__).with_name("index.html").read_bytes()


class Handler(BaseHTTPRequestHandler):
    def send(self, payload, code=200):
        page = isinstance(payload, bytes)
        data = payload if page else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if page else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            return self.send(html)
        self.send_error(404)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < n <= 4096:
                raise ValueError()
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError()
        except ValueError:
            return self.send({"reason": "Expected a small JSON object."}, 400)
        try:
            self.dispatch(body)
        except sqlite3.Error:
            self.send({"status": "unavailable", "reason": "Calendar unavailable. Check the same request again."}, 503)

    def dispatch(self, body):
        if self.path == "/receipt":
            if set(body) != {"quote_id", "command_id"}:
                return self.send({"status": "rejected", "reason": "Check receipt fields."}, 400)
            return self.send(desk.receipt(**body))
        if self.path == "/quote":
            return self.send(desk.quote(body))
        if self.path == "/confirm":
            if set(body) != {"quote_id", "command_id", "approved"}:
                return self.send({"status": "rejected", "reason": "Check confirmation fields."}, 400)
            return self.send(desk.confirm(**body))
        if self.path == "/compete" and isinstance(body.get("quote_id"), str):
            return self.send(desk.compete(body["quote_id"]))
        self.send_error(404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=str(Path(__file__).with_name("calendar.sqlite3")),
                        help="Calendar path or :memory: for a disposable demo")
    args = parser.parse_args()
    print("Calendar", args.database, flush=True)
    with Desk(database=args.database) as desk, ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("Studio desk at http://127.0.0.1:8765   •   Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
