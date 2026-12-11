"""Drive the local operator API through real loopback requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from threading import Thread
import time
import unittest
from unittest.mock import patch

import live


class LiveShift(unittest.TestCase):
    def setUp(self):
        http = self.enterContext(live.server(0))
        self.host, self.port = http.server_address
        self.desk_key = http.desk_key
        self.origin = f"http://{self.host}:{self.port}"
        thread = Thread(target=http.serve_forever, args=(0.03,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)

    def call(self, path="/state", body=None, headers=None, status=200):
        with closing(HTTPConnection(self.host, self.port, timeout=5)) as conn:
            if body is None:
                conn.request("GET", path, headers={"X-Timbre-Desk": self.desk_key})
            else:
                fields = {"Origin": self.origin, "Content-Type": "application/json",
                          "X-Timbre-Desk": self.desk_key}
                fields.update(headers or {})
                conn.request("POST", path, body if isinstance(body, str) else json.dumps(body), fields)
            res = conn.getresponse()
            data = json.loads(res.read())
            self.assertEqual(res.status, status, data)
            self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
            return data

    def await_phase(self, phase):
        end = time.monotonic() + 15
        while time.monotonic() < end:
            state = self.call()
            if state["phase"] == phase:
                return state
            self.assertEqual(state["phase"], "processing", state)
            time.sleep(0.02)
        self.fail(f"Timed out waiting for {phase}")

    def test_booking_recovery_and_invoice_replay(self):
        self.assertEqual(self.call(), {"phase": "ready"})
        self.call("/start", {})
        first = self.await_phase("approval")["offer"]
        self.assertEqual((first["room"], first["amount_minor"]), ("Birch", 33000))
        self.call("/decide", dict(quote_id=first["quote_id"], approve=True))
        second = self.await_phase("approval")["offer"]
        self.assertEqual((second["room"], second["amount_minor"]), ("Cedar", 54000))
        self.call("/decide", dict(quote_id=first["quote_id"], approve=True), status=409)
        self.call("/decide", dict(quote_id=second["quote_id"], approve=True))
        report = self.await_phase("done")["report"]
        approvals = [e for e in report["events"] if e["type"] == "approved"]
        self.assertEqual([e["quote_id"] for e in approvals], [first["quote_id"], second["quote_id"]])
        self.assertEqual([e["source"] for e in approvals], ["operator", "operator"])
        self.assertEqual(report["metrics"]["unresolved_after_recovery"], 0)
        self.assertIn("receipt_recovered", [e["type"] for e in report["events"]])
        self.assertEqual(self.call("/bill", {"fault": True})["billing"]["status"], "rejected")
        self.assertEqual(self.call("/bill", {"fault": False})["billing"]["added_minor"], 54000)
        self.assertEqual(self.call("/bill", {"fault": True})["billing"]["added"], 0)
        final = self.call("/bill", {"fault": False})
        self.assertEqual(final["report"], report)
        self.assertEqual(final["billing"]["replayed"], 1)
        self.assertEqual(final["billing"]["total"], 1)

    def test_replacement_requires_a_fresh_decision(self):
        self.call("/start", {})
        first = self.await_phase("approval")["offer"]
        self.call("/decide", dict(quote_id=first["quote_id"], approve=True))
        second = self.await_phase("approval")["offer"]
        self.call("/decide", dict(quote_id=second["quote_id"], approve=False))
        self.assertEqual(self.await_phase("done")["report"]["invoices"], [])
        self.call("/bill", {"fault": False}, status=409)

    def test_invalid_and_concurrent_decisions(self):
        self.call("/start", {})
        qid = self.await_phase("approval")["offer"]["quote_id"]
        self.call("/start", {}, status=409)
        self.call("/bill", {"fault": False}, status=409)
        self.call("/decide", dict(quote_id=qid, approve=1), status=400)
        self.call("/decide", dict(quote_id=qid, approve=True, amount_minor=1), status=400)
        self.call("/decide", dict(quote_id="stale", approve=True), status=409)
        def decline(_):
            with closing(HTTPConnection(self.host, self.port, timeout=5)) as conn:
                conn.request("POST", "/decide", json.dumps(dict(quote_id=qid, approve=False)),
                             {"Origin": self.origin, "Content-Type": "application/json",
                              "X-Timbre-Desk": self.desk_key})
                res = conn.getresponse()
                res.read()
                return res.status
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(decline, range(2))), [200, 409])
        self.assertFalse(self.await_phase("done")["report"]["bookings"])

    def test_only_local_json_commands(self):
        self.call("/start", {}, {"Host": "localhost"}, 403)
        self.call("/start", {}, {"Origin": "null"}, 403)
        self.call("/start", {}, {"Content-Type": "text/plain"}, 400)
        for raw in ('{"a":1,"a":2}', "[]", "null", "{", " " * 1030):
            self.call("/start", raw, status=400)
        self.assertEqual(self.call()["phase"], "ready")

    def test_worker_error_is_visible(self):
        with patch("pilot.run", side_effect=RuntimeError("Calendar unavailable")):
            self.call("/start", {})
            self.assertEqual(self.await_phase("error")["error"], "Calendar unavailable")


if __name__ == "__main__":
    unittest.main()
