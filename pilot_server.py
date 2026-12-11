"""A disposable loopback process for the recovery experiment only."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection, RemoteDisconnected
from http.server import ThreadingHTTPServer
import json
import multiprocessing
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "studio-lab"))
import app
from studio import Desk, SLOTS

AFTER_COMMIT = 71


class DrillHandler(app.Handler):
    def log_message(self, *args):
        pass  # Keep stdout machine-readable.

    def send(self, payload, code=200):
        # app.Handler calls send only once Desk.confirm has left its transaction.
        if (self.path == "/confirm" and self.server.drop_reply
                and isinstance(payload, dict) and payload.get("status") == "booked"):
            os._exit(AFTER_COMMIT)  # Terminate this child before any HTTP bytes.
        super().send(payload, code)


def serve(database, drop_reply, ready):
    with Desk(database=database) as calendar, ThreadingHTTPServer(
            ("127.0.0.1", 0), DrillHandler) as server:
        app.desk = calendar
        server.drop_reply = drop_reply
        ready.send(server.server_port)
        ready.close()
        server.serve_forever()


class InterruptedAfterCommit(Exception):
    pass


class Calendar:
    def __init__(self, database):
        self.database = database
        self.process = None

    def start(self, drop_reply):
        ctx = multiprocessing.get_context("spawn")
        reader, writer = ctx.Pipe(duplex=False)
        with reader, writer:
            self.process = ctx.Process(target=serve, args=(self.database, drop_reply, writer))
            self.process.start()
            writer.close()
            if not reader.poll(10):
                raise RuntimeError("Calendar startup timed out.")
            self.port = reader.recv()

    def close(self):
        if self.process is not None:
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(timeout=5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()
            self.process.close()
            self.process = None

    def restart(self):
        self.close()
        self.start(drop_reply=False)

    def post(self, path, payload):
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=10)) as conn:
            conn.request("POST", "/" + path, json.dumps(payload),
                         {"Content-Type": "application/json"})
            try:
                res = conn.getresponse()
            except (RemoteDisconnected, ConnectionResetError) as exc:
                self.process.join(timeout=5)
                if path == "confirm" and self.process.exitcode == AFTER_COMMIT:
                    raise InterruptedAfterCommit from exc
                raise
            if res.status != 200:
                raise RuntimeError(f"{path} returned HTTP {res.status}. Stop and reconcile.")
            return json.loads(res.read())


@contextmanager
def calendar_process(database, drop_reply=True):
    service = Calendar(database)
    try:
        service.start(drop_reply)
        yield service
    finally:
        service.close()
