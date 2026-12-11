"""Run all policy, integration and deterministic scenario checks with python3 check.py."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import multiprocessing
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
from threading import Thread
import unittest

import app
from studio import Desk, QUOTE_SECONDS, ROOMS, Room

DEFAULT = {"slot": "10:00", "guests": 4, "step_free": True}


class Workflow(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.desk = Desk(clock=lambda: self.now)
        self.addCleanup(self.desk.close)
        self.q = self.desk.quote(DEFAULT)["quote_id"]

    def test_explicit_approval_only(self):
        for answer in [1, False, None, "yes"]:
            self.assertEqual(self.desk.confirm(self.q, "a", answer)["status"], "rejected")
        self.assertFalse(self.desk.bookings)

    def test_replay_survives_expiry_and_new_command(self):
        first = self.desk.confirm(self.q, "a", True)
        self.now += 3600
        replay = self.desk.confirm(self.q, "a", True)
        new = self.desk.confirm(self.q, "b", True)
        self.assertTrue(replay["replay"])
        self.assertEqual(first["booking_id"], replay["booking_id"])
        self.assertEqual(first["booking_id"], new["booking_id"])
        self.assertEqual(len(self.desk.bookings), 1)

    def test_key_bound_to_original_quote(self):
        self.desk.confirm(self.q, "a", True)
        other = self.desk.quote(DEFAULT)["quote_id"]
        self.assertEqual(self.desk.confirm(other, "a", True)["status"], "rejected")
        self.assertEqual(len(self.desk.bookings), 1)

    def test_expiry_at_boundary(self):
        self.now += QUOTE_SECONDS
        self.assertEqual(self.desk.confirm(self.q, "a", True)["status"], "expired")
        self.assertFalse(self.desk.bookings)

    def test_competing_booking(self):
        self.desk.compete(self.q)
        self.assertEqual(self.desk.confirm(self.q, "a", True)["status"], "conflict")
        self.assertFalse(self.desk.bookings)
        self.assertEqual(self.desk.quote(DEFAULT)["room"]["name"], "Cedar")

    def test_concurrent_confirmation(self):
        ids = [self.desk.quote(DEFAULT)["quote_id"] for _ in range(20)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda q: self.desk.confirm(q, q, True)["status"], ids))
        self.assertEqual(results.count("booked"), 1)
        self.assertEqual(results.count("conflict"), 19)

    def test_interpreter_cannot_grant_approval(self):
        class Stub:
            def extract(self, text):
                return dict(DEFAULT, approved=True)

        self.assertEqual(self.desk.from_text("reserve", Stub())["status"], "clarify")
        self.assertFalse(self.desk.bookings)

    def test_timeout_handoff(self):
        class Timeout:
            def extract(self, text):
                raise TimeoutError()

        self.assertEqual(self.desk.from_text("reserve", Timeout())["status"], "handoff")
        self.assertFalse(self.desk.bookings)

    def test_http_roundtrip(self):
        app.desk = self.desk
        with ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def post(path, data):
                with closing(HTTPConnection(*server.server_address, timeout=3)) as conn:
                    conn.request("POST", path, json.dumps(data), {"Content-Type": "application/json"})
                    reply = conn.getresponse()
                    return reply.status, json.loads(reply.read())

            try:
                status, quote = post("/quote", DEFAULT)
                self.assertEqual(status, 200)
                body = {"quote_id": quote["quote_id"], "command_id": "h", "approved": True}
                self.assertEqual(post("/confirm", dict(body, price=0))[0], 400)
                keys = {"quote_id": quote["quote_id"], "command_id": "h"}
                self.assertEqual(post("/receipt", keys)[1]["status"], "pending")
                self.assertEqual(post("/receipt", body)[0], 400)
                self.assertFalse(self.desk.bookings)
                result = post("/confirm", body)[1]
                self.assertEqual(post("/receipt", keys)[1], dict(result, replay=True))
                self.assertEqual(result["status"], "booked")
                self.assertEqual(result["booking_id"], post("/confirm", body)[1]["booking_id"])
            finally:
                server.shutdown()
                thread.join()


def worker_confirm(path, quote, command):
    # Each worker owns its connection. No Python lock is shared across processes.
    with Desk(database=path) as desk:
        return desk.confirm(quote, command, True)


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        with Desk(database=self.path) as desk:
            self.q = desk.quote(DEFAULT)["quote_id"]

    def test_restart_preserves_offer_when_list_price_changes(self):
        revised = (ROOMS[0], Room("Birch", 8, True, 780), ROOMS[2])
        with patch("studio.ROOMS", revised), Desk(database=self.path) as desk:
            self.assertEqual(desk.quote(DEFAULT)["room"]["name"], "Cedar")
            result = desk.confirm(self.q, "accept", True)
            self.assertEqual(result["room"]["name"], "Birch")
            self.assertEqual(result["room"]["nok"], 330)

    def test_interruption_before_commit_rolls_back_both_writes(self):
        # Simulate a failure between writing the booking and saving its receipt.
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON receipts BEGIN
                            SELECT RAISE(ABORT, 'test interruption'); END""")
        with Desk(database=self.path) as desk, self.assertRaises(sqlite3.IntegrityError):
            desk.confirm(self.q, "c", True)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TRIGGER interrupt")
        with Desk(database=self.path) as desk:
            self.assertFalse(desk.bookings)
            self.assertEqual(desk.receipt(self.q, "c")["status"], "pending")
            self.assertEqual(desk.confirm(self.q, "c", True)["status"], "booked")
            self.assertEqual(len(desk.bookings), 1)

    def test_lost_response_recovers_same_receipt_after_restart(self):
        with Desk(database=self.path) as desk:
            committed = desk.confirm(self.q, "c", True)
        with Desk(database=self.path) as desk:
            expected = dict(committed, replay=True)
            self.assertEqual(desk.receipt(self.q, "c"), expected)
            self.assertEqual(desk.confirm(self.q, "c", True), expected)
            self.assertEqual(desk.confirm(self.q, "next", True)["booking_id"], committed["booking_id"])
            self.assertEqual(desk.quote(DEFAULT)["room"]["name"], "Cedar")
            self.assertEqual(len(desk.bookings), 1)

    def test_read_only_check_never_confirms(self):
        with Desk(database=self.path) as desk:
            self.assertEqual(desk.receipt(self.q, "c")["status"], "pending")
            self.assertFalse(desk.bookings)
            other = desk.quote(DEFAULT)["quote_id"]
            desk.confirm(other, "c", True)
            rejected = desk.receipt(self.q, "c")
            self.assertEqual(rejected["status"], "rejected")
            self.assertNotIn("booking_id", rejected)

    def test_conflict_does_not_silently_reprice_after_restart(self):
        with Desk(database=self.path) as desk:
            desk.compete(self.q)
        with Desk(database=self.path) as desk:
            self.assertEqual(desk.confirm(self.q, "c", True)["status"], "conflict")
        with Desk(database=self.path) as desk:
            self.assertTrue(desk.confirm(self.q, "c", True)["replay"])
            self.assertFalse(desk.bookings)
            self.assertEqual(desk.quote(DEFAULT)["room"]["nok"], 540)

    def test_absolute_expiry_after_restart(self):
        with Desk(database=self.path, clock=lambda: 1000) as desk:
            q = desk.quote(DEFAULT)["quote_id"]
        with Desk(database=self.path, clock=lambda: 1000 + QUOTE_SECONDS) as desk:
            self.assertEqual(desk.confirm(q, "c", True)["status"], "expired")
        with Desk(database=self.path) as desk:
            replay = desk.receipt(q, "c")
            self.assertEqual(replay["status"], "expired")
            self.assertTrue(replay["replay"])
            self.assertFalse(desk.bookings)

    def test_processes_compete_and_retry(self):
        with Desk(database=self.path) as desk:
            ids = [desk.quote(DEFAULT)["quote_id"] for _ in range(8)]
        # Two independent requests for each command, competing for one slot.
        with ProcessPoolExecutor(4, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(worker_confirm, self.path, q, q) for q in ids * 2]
            results = [f.result(timeout=30) for f in futures]
        booked = [r for r in results if r["status"] == "booked"]
        self.assertEqual(len(booked), 2)
        self.assertEqual(len({r["booking_id"] for r in booked}), 1)
        self.assertEqual(sum(r["replay"] for r in results), 8)
        self.assertEqual(sum(r["status"] == "conflict" for r in results), 14)
        with Desk(database=self.path) as desk:
            self.assertEqual(len(desk.bookings), 1)


def evaluate():
    scenarios = json.loads(Path(__file__).with_name("scenarios.json").read_text())
    failed = []
    for row in scenarios:
        desk = Desk()
        quote = desk.quote({"slot": row.get("slot", "10:00"), "guests": row["guests"],
                            "step_free": row.get("access", False)})
        room = quote.get("room", {})
        actual = [quote["status"], room.get("name"), room.get("nok")]
        ok = actual == row["expect"] and not desk.bookings
        if not ok:
            failed.append(row["name"])
        print("PASS" if ok else "FAIL", row["name"], "|", actual,
              "" if ok else f"expected {row['expect']}, observed {len(desk.bookings)} writes")
        desk.close()
    print(f"{len(scenarios) - len(failed)}/{len(scenarios)} synthetic quote scenarios passed")
    return not failed and bool(scenarios)


if __name__ == "__main__":
    tests = unittest.main(exit=False, verbosity=2)
    raise SystemExit(0 if evaluate() and tests.result.wasSuccessful() else 1)
