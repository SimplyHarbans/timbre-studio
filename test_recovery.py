"""Exercise durable recovery in separate desk processes with fresh HTTP clients."""
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import os
from queue import Queue
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from urllib.parse import urlsplit

from live import DESK_INTERRUPTED

ROOT = Path(__file__).resolve().parent


class DurableShift(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.process = None
        self.port = 0
        self.addCleanup(self.stop)

    def launch(self, interrupt=False):
        args = ["--interrupt-after-commit"] if interrupt else []
        self.process = subprocess.Popen(
            [sys.executable, "-B", "live.py", "--data-dir", str(self.directory),
             "--port", str(self.port), *args], cwd=ROOT, stdout=subprocess.PIPE, text=True,
        )
        ready = Queue()
        Thread(target=lambda pipe: ready.put(pipe.readline()),
               args=(self.process.stdout,), daemon=True).start()
        url = urlsplit(ready.get(timeout=10).strip())
        self.assertEqual(url.hostname, "127.0.0.1")
        self.port = url.port
        self.key = url.fragment.removeprefix("desk=")

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None:
                if os.name == "posix":
                    self.process.send_signal(signal.SIGINT)
                else:
                    self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
            self.process.stdout.close()
            self.process = None

    def request(self, path, body=None, *, desk=None, token=None, status=200):
        headers = {}
        if desk is not None:
            headers["X-Timbre-Desk"] = desk
        if token is not None:
            headers["X-Timbre-Receipt"] = token
        if body is not None:
            headers.update({"Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{self.port}"})
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as conn:
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body), headers)
            response = conn.getresponse()
            data = json.loads(response.read())
            self.assertEqual(response.status, status, data)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            return data

    def desk(self, path="/state", body=None, status=200):
        return self.request(path, body, desk=self.key, status=status)

    def await_phase(self, phase):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            state = self.desk()
            if state["phase"] == phase:
                return state
            self.assertEqual(state["phase"], "processing", state)
            time.sleep(0.02)
        self.fail(f"Desk did not reach {phase}")

    def cedar(self):
        self.desk("/start", {})
        birch = self.await_phase("approval")["offer"]
        self.desk("/decide", {"quote_id": birch["quote_id"], "approve": True})
        cedar = self.await_phase("approval")["offer"]
        self.assertEqual((cedar["room"], cedar["amount_minor"]), ("Cedar", 54000))
        self.assertEqual(self.request("/receipt", token=birch["recovery_token"]), {"status": "conflict"})
        return birch, cedar

    def test_lost_response_both_processes_exit_and_fresh_client_reads_original_receipt(self):
        self.launch(interrupt=True)
        old_key = self.key
        birch, cedar = self.cedar()
        token = cedar["recovery_token"]
        self.assertEqual(self.request("/receipt", token=token), {"status": "unapproved"})
        self.desk("/decide", {"quote_id": cedar["quote_id"], "approve": True})
        self.assertEqual(self.process.wait(timeout=10), DESK_INTERRUPTED)
        self.stop()

        with closing(sqlite3.connect(self.directory / "calendar.sqlite3")) as db:
            ((booking_id,),) = db.execute("SELECT booking_id FROM calendar WHERE booking_id IS NOT NULL")
        with closing(sqlite3.connect(self.directory / "recovery.sqlite3")) as db:
            for (stored,) in db.execute("SELECT digest FROM offers"):
                self.assertNotIn(stored, (token, birch["recovery_token"]))
        self.launch()
        self.assertNotEqual(self.key, old_key)
        self.request("/state", desk=old_key, status=403)
        self.request("/state", status=403)
        self.request("/state", desk=token, status=403)
        self.request("/state", token=token, status=403)
        self.request("/start", {}, status=403)
        self.request("/decide", {"quote_id": cedar["quote_id"], "approve": True}, desk=token, status=403)
        self.request("/bill", {"fault": False}, token=token, status=403)
        self.request("/receipt", {}, desk=self.key, token=token, status=400)
        self.request("/receipt", token=self.key, status=404)
        self.request("/receipt", token="Z" * 43, status=404)
        self.request("/receipt", status=404)
        self.assertEqual(self.request("/receipt", token=birch["recovery_token"]), {"status": "conflict"})
        expected = dict(status="booked", booking_id=booking_id, room="Cedar", slot="10:00",
                        amount_minor=54000, currency="NOK")
        files = ("calendar.sqlite3", "recovery.sqlite3")
        before = [(self.directory / file).read_bytes() for file in files]
        for _ in range(3):
            self.assertEqual(self.request("/receipt", token=token), expected)
        self.assertEqual(before, [(self.directory / file).read_bytes() for file in files])
        self.assertFalse((self.directory / "register.sqlite3").exists())
        restarted = self.desk()
        self.assertEqual(restarted["receipt"], expected)
        self.assertEqual(restarted["invoice_status"], "proposed")
        handoff = restarted["recovered_report"]
        self.assertEqual(handoff, dict(
            schema="timbre.pilot.v1", scope="recovered_confirmation", invoice_status="proposed",
            bookings=[dict(booking_id=booking_id, request_id="R-101", customer_id="BAND-04",
                           room="Cedar", slot="10:00", amount_minor=54000, currency="NOK")],
            invoices=[], events=[],
        ))
        self.desk("/start", {}, status=409)
        self.desk("/decide", {"quote_id": cedar["quote_id"], "approve": True}, status=409)
        self.assertEqual(self.desk("/bill", {"fault": True})["billing"]["status"], "rejected")
        first = self.desk("/bill", {"fault": False})["billing"]
        self.assertEqual((first["added"], first["replayed"], first["added_minor"]), (1, 0, 54000))
        rejected = self.desk("/bill", {"fault": True})
        self.assertEqual(rejected["billing"]["status"], "rejected")
        self.assertEqual(rejected["invoice_status"], "registered")
        self.stop()
        self.launch()
        restarted = self.desk()
        self.assertEqual(restarted["invoice_status"], "registered")
        self.assertNotIn("billing", restarted)
        registered = restarted["recovered_report"]
        self.assertEqual(registered["events"], [])
        self.assertEqual(registered["invoice_status"], "registered")
        replay = self.desk("/bill", {"fault": False})["billing"]
        self.assertEqual((replay["added"], replay["replayed"], replay["total"]), (0, 1, 1))
        with closing(sqlite3.connect(self.directory / "register.sqlite3")) as db:
            [(stored_id, claim)] = db.execute("SELECT booking_id, claim FROM register")
        self.assertEqual(stored_id, booking_id)
        self.assertEqual(json.loads(claim)[0]["amount_minor"], 54000)
        self.assertEqual(registered["invoices"], [json.loads(claim)[0]])
        self.assertEqual(registered["bookings"], handoff["bookings"])
        self.assertEqual(self.request("/receipt", token=token), expected)

    def test_full_pilot_invoice_can_be_replayed_from_restarted_desk(self):
        self.launch()
        _, cedar = self.cedar()
        self.desk("/decide", {"quote_id": cedar["quote_id"], "approve": True})
        completed = self.await_phase("done")["report"]
        self.assertEqual(len(completed["suggestions"]), 6)
        self.assertEqual(self.desk("/bill", {"fault": False})["billing"]["added"], 1)
        self.stop()
        self.launch()
        result = self.desk("/bill", {"fault": False})["billing"]
        self.assertEqual((result["added"], result["replayed"], result["total"]), (0, 1, 1))

    def test_decline_stays_declined(self):
        self.launch()
        _, cedar = self.cedar()
        self.desk("/decide", {"quote_id": cedar["quote_id"], "approve": False})
        self.assertEqual(self.await_phase("done")["report"]["bookings"], [])
        self.stop()
        self.launch()
        self.assertEqual(self.request("/receipt", token=cedar["recovery_token"]), {"status": "declined"})
        self.desk("/bill", {"fault": False}, status=409)

    def test_missing_consent_after_restart_cannot_authorize_booking(self):
        self.launch()
        self.desk("/start", {})
        offer = self.await_phase("approval")["offer"]
        self.stop()
        self.launch()
        self.assertEqual(self.request("/receipt", token=offer["recovery_token"]), {"status": "unapproved"})
        self.desk("/decide", {"quote_id": offer["quote_id"], "approve": True}, status=409)
        self.desk("/bill", {"fault": False}, status=409)

    def test_saved_approval_without_calendar_receipt_stays_unresolved(self):
        self.launch()
        _, cedar = self.cedar()
        self.stop()
        # Model a stop between the saved decision and the calendar command.
        from recovery import Recovery
        self.assertTrue(Recovery(self.directory).decide(cedar["quote_id"], True))
        self.launch()
        self.assertEqual(self.request("/receipt", token=cedar["recovery_token"]), {"status": "pending"})
        self.desk("/bill", {"fault": False}, status=409)
        with closing(sqlite3.connect(self.directory / "calendar.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(booking_id) FROM calendar").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
