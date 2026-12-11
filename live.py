"""Run one interactive shift from local synthetic fixtures. Restart for a new shift."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Condition, Thread

import billing
import pilot


class Shift:
    def __init__(self, db):
        self.db = db
        self.changed = Condition()
        self.state = {"phase": "ready"}
        self.worker = None
        self.closed = False

    def close(self):
        with self.changed:
            self.closed = True
            self.changed.notify_all()
        if self.worker:
            self.worker.join()

    def review_quote(self, quote_id, terms):
        with self.changed:
            self.state = dict(phase="approval", offer=dict(terms, quote_id=quote_id))
            self.changed.wait_for(lambda: self.closed or self.state["phase"] != "approval")
            if self.closed:
                raise RuntimeError("Shift stopped.")
            return self.approved

    def work(self):
        try:
            rows = pilot.read(pilot.FIXTURES / "requests.json")
            final = dict(phase="done", report=pilot.run(rows, self))
        except Exception as exc:
            final = dict(phase="error", error=str(exc) or "Pilot stopped. Restart this shift.")
        with self.changed:
            self.state = final

    def receive(self, fault):
        copy = deepcopy(self.state["report"])
        if fault:
            copy["invoices"][0]["amount_minor"] += 1
        try:
            result = billing.register(copy, self.db)
        except (ValueError, sqlite3.Error) as exc:
            result = dict(status="rejected", reason=str(exc), added=0, replayed=0,
                          total=None, added_minor=0, currency="NOK")
        self.state = dict(self.state, billing=result)

    def action(self, path, body):
        # Consume the active quote before releasing the lock, even on decline.
        with self.changed:
            phase = self.state["phase"]
            if self.closed:
                return 409, {"error": "Shift closed."}
            if path == "/start" and body == {}:
                if phase == "ready":
                    self.state = {"phase": "processing"}
                    self.worker = Thread(target=self.work)
                    self.worker.start()
                    return 200, self.state
            elif (path == "/decide" and set(body) == {"quote_id", "approve"}
                  and isinstance(body["quote_id"], str) and type(body["approve"]) is bool):
                if phase == "approval" and body["quote_id"] == self.state["offer"]["quote_id"]:
                    self.approved = body["approve"]
                    self.state = {"phase": "processing"}
                    self.changed.notify_all()
                    return 200, self.state
            elif path == "/bill" and set(body) == {"fault"} and type(body["fault"]) is bool:
                if phase == "done" and self.state["report"]["invoices"]:
                    self.receive(body["fault"])
                    return 200, self.state
            else:
                return 400, dict(self.state, error="Invalid command or fields.")
            return 409, dict(self.state, error="Command no longer applies to this shift.")


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def send(self, code, payload, mime="application/json"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def local(self, post=False):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get_all("Host") == [host] and
                (not post or self.headers.get_all("Origin") == ["http://" + host]))

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "Use the printed loopback URL."})
        if self.path == "/":
            return self.send(200, (pilot.ROOT / "live.html").read_bytes(), "text/html")
        if self.path == "/state":
            with self.server.shift.changed:
                state = self.server.shift.state
            return self.send(200, state)
        self.send(404, {"error": "Unknown path."})

    def do_POST(self):
        if not self.local(post=True):
            return self.send(403, {"error": "Use the printed loopback URL."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if (self.headers.get_content_type() != "application/json" or not 1 <= size <= 1024
                    or len(self.headers.get_all("Content-Length")) != 1 or "Transfer-Encoding" in self.headers):
                raise ValueError
            body = json.loads(self.rfile.read(size).decode(), object_pairs_hook=billing.unique_json)
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, TimeoutError):
            return self.send(400, {"error": "Expected a small JSON object."})
        self.send(*self.server.shift.action(self.path, body))


@contextmanager
def server(port=8765):
    with TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
        http.shift = Shift(Path(tmp) / "register.sqlite3")
        try:
            yield http
        finally:
            http.shift.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    with server(parser.parse_args().port) as http:
        print(f"http://127.0.0.1:{http.server_port}/  ·  Ctrl-C to end this shift", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
