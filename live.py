"""Run a local synthetic studio shift with private coordinator and recovery links."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from tempfile import TemporaryDirectory
from threading import Condition, Thread

import billing
import pilot
from recovery import Recovery

DESK_INTERRUPTED = 72


def interrupt_desk():
    # The calendar child already exited after SQLite committed, before replying.
    os._exit(DESK_INTERRUPTED)


class Shift:
    def __init__(self, db, recovery=None, interrupt=False):
        self.db = db
        self.recovery = recovery
        self.interrupt = interrupt
        self.changed = Condition()
        self.state = {"phase": "resumed" if recovery and recovery.started() else "ready"}
        self.worker = None
        self.closed = False

    def close(self):
        with self.changed:
            self.closed = True
            self.changed.notify_all()
        if self.worker:
            self.worker.join()

    def snapshot(self):
        with self.changed:
            state = self.state.copy()
            phase = state["phase"]
            if phase == "resumed":
                row = self.recovery.find()
                receipt = self.recovery.outcome(row)
                state["receipt"] = receipt
                report = self.recovery.invoice_report(row, receipt)
            else:
                report = state.get("report") if phase == "done" else None
            if report and report["invoices"]:
                status, invoice = billing.registration(report, self.db)
                state["invoice_status"] = status
                if phase == "resumed":
                    state["recovered_report"] = dict(
                        schema=report["schema"], scope="recovered_confirmation",
                        invoice_status=status, bookings=report["bookings"],
                        invoices=[invoice] if invoice is not None else [], events=[],
                    )
            return state

    def review_quote(self, quote_id, terms):
        with self.changed:
            offer = dict(terms, quote_id=quote_id)
            if self.recovery:
                offer["recovery_token"] = self.recovery.issue(quote_id, terms)
            self.state = dict(phase="approval", offer=offer)
            self.changed.wait_for(lambda: self.closed or self.state["phase"] != "approval")
            if self.closed:
                raise RuntimeError("Shift stopped.")
            return self.approved

    def work(self):
        try:
            rows = pilot.read(pilot.FIXTURES / "requests.json")
            report = pilot.run(rows, self, database=self.recovery.calendar if self.recovery else None,
                               on_interruption=interrupt_desk if self.interrupt else None)
            final = dict(phase="done", report=report)
        except Exception as exc:
            final = dict(phase="error", error=str(exc) or "Pilot stopped. Restart this shift.")
        with self.changed:
            self.state = final

    def receive(self, report, fault):
        copy = deepcopy(report)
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
                if phase == "ready" and (self.recovery is None or self.recovery.start()):
                    self.state = {"phase": "processing"}
                    self.worker = Thread(target=self.work)
                    self.worker.start()
                    return 200, self.state
            elif (path == "/decide" and set(body) == {"quote_id", "approve"}
                  and isinstance(body["quote_id"], str) and type(body["approve"]) is bool):
                if phase == "approval" and body["quote_id"] == self.state["offer"]["quote_id"]:
                    if self.recovery and not self.recovery.decide(body["quote_id"], body["approve"]):
                        return 409, {"error": "That offer already has a decision."}
                    self.approved = body["approve"]
                    self.state = {"phase": "processing"}
                    self.changed.notify_all()
                    return 200, self.state
            elif path == "/bill" and set(body) == {"fault"} and type(body["fault"]) is bool:
                report = (self.state["report"] if phase == "done" else
                          self.recovery.current_invoice_report() if phase == "resumed" else None)
                if report and report["invoices"]:
                    self.receive(report, body["fault"])
                    return 200, self.snapshot()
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
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; "
                         "script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self, post=False):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get_all("Host") == [host] and
                (not post or self.headers.get_all("Origin") == ["http://" + host]))

    def coordinator(self):
        keys = self.headers.get_all("X-Timbre-Desk", [])
        return (len(keys) == 1 and keys[0].isascii()
                and compare_digest(keys[0], self.server.desk_key))

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "Use the printed loopback URL."})
        if self.path in ("/", "/recovery"):
            page = "live.html" if self.path == "/" else "recovery.html"
            return self.send(200, (pilot.ROOT / page).read_bytes(), "text/html")
        if self.path == "/receipt":
            keys = self.headers.get_all("X-Timbre-Receipt", [])
            recovery = self.server.shift.recovery
            try:
                result = recovery.lookup(keys[0]) if recovery and len(keys) == 1 else {"status": "unknown"}
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                return self.send(503, {"status": "unavailable"})
            return self.send(404 if result["status"] == "unknown" else 200, result)
        if self.path == "/state":
            if not self.coordinator():
                return self.send(403, {"error": "Open the coordinator link printed in the terminal."})
            try:
                state = self.server.shift.snapshot()
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                return self.send(503, {"error": "Shift store unavailable. Check the terminal."})
            return self.send(200, state)
        self.send(404, {"error": "Unknown path."})

    def do_POST(self):
        if not self.local(post=True) or not self.coordinator():
            return self.send(403, {"error": "Open the coordinator link printed in the terminal."})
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
        try:
            result = self.server.shift.action(self.path, body)
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return self.send(503, {"error": "Shift store unavailable. Check the terminal."})
        self.send(*result)


@contextmanager
def server(port=8765, directory=None, interrupt=False):
    with TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
        recovery = Recovery(directory) if directory is not None else None
        http.desk_key = token_urlsafe(32)
        http.shift = Shift(recovery.register if recovery else Path(tmp) / "register.sqlite3",
                           recovery, interrupt)
        try:
            yield http
        finally:
            http.shift.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=Path(".timbre-desk"),
                        help="Local database directory for one synthetic shift")
    parser.add_argument("--interrupt-after-commit", action="store_true",
                        help="Exit the desk and calendar after a booking commits, before receipt recovery")
    args = parser.parse_args()
    # Database files belong to the local OS account, like the printed links.
    os.umask(0o077)
    with server(args.port, args.data_dir, args.interrupt_after_commit) as http:
        print(f"http://127.0.0.1:{http.server_port}/#desk={http.desk_key}", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
