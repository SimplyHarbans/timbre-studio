"""Exercise intake, operator choices, real loopback transport and storage."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pilot

INBOX = pilot.read(pilot.FIXTURES / "requests.json")
DECISIONS = pilot.read(pilot.FIXTURES / "decisions.json")


class Intake(unittest.TestCase):
    def test_translation_does_not_forward_envelope(self):
        proposal = INBOX[0]["proposal"]
        self.assertEqual(pilot.translate("R-101", proposal),
                         ("quote", {"slot": "10:00", "guests": 4, "step_free": True}))
        for change in [{"approved": True}, {"id": "another"}, {"status": "confirm"}]:
            self.assertEqual(pilot.translate("R-101", dict(proposal, **change)), ("rejected", {}))
        for change in [{"step_free": 1}, {"guests": True}, {"slot": "10:30"}]:
            self.assertEqual(pilot.translate("R-101", dict(proposal, **change)), ("clarify", {}))
        incomplete = dict(proposal)
        del incomplete["step_free"]
        self.assertEqual(pilot.translate("R-101", incomplete), ("clarify", {}))

    def test_repeated_json_member_stops_import(self):
        with self.assertRaises(ValueError):
            pilot.parse('[{"approved":true,"approved":false}]')

    def test_conflicting_duplicate_fails_before_first_write(self):
        rows = deepcopy(INBOX)
        rows[-1]["proposal"]["step_free"] = 1
        with patch("pilot.calendar_process") as server, self.assertRaises(ValueError):
            pilot.run(rows, pilot.replay(DECISIONS))
        server.assert_not_called()

    def test_no_unexpected_envelope_actions(self):
        with self.assertRaises(ValueError):
            pilot.check_batch([dict(INBOX[0], approve=True)])


class DeskPilot(unittest.TestCase):
    def test_rehearsal_crash_and_reconciliation(self):
        report = pilot.run(INBOX, pilot.replay(DECISIONS))
        self.assertEqual(report["schema"], "timbre.pilot.v1")
        self.assertEqual(report["suggestions"], [
            {"request_id": row["request_id"], "queue": pilot.suggest(row["message"])}
            for row in INBOX[:-1]
        ])
        self.assertEqual(report["metrics"], {
            "input_rows": 7, "unique_requests": 6, "duplicate_rows": 1,
            "approvals": 2, "conflicts": 1, "database_bookings": 1,
            "unresolved_before_recovery": 1, "unresolved_after_recovery": 0,
            "exported_invoices": 1,
        })
        events = report["events"]
        self.assertEqual([e["type"] for e in events], [
            "quoted", "competing_booking", "approved", "conflict", "quoted",
            "approved", "response_lost", "service_restarted", "receipt_recovered",
            "retry_replayed", "booked", "invoice_exported", "clarify", "rejected",
            "handoff", "policy_cited", "policy_withheld", "duplicate_skipped"
        ])
        self.assertEqual(events[15]["clause_id"], "H-02")
        self.assertNotIn("clause_id", events[16])
        self.assertEqual([e["amount_minor"] for e in events if e["type"] == "approved"],
                         [33000, 54000])
        self.assertNotEqual(events[0]["quote_id"], events[4]["quote_id"])
        self.assertEqual(events[6]["command_id"], events[8]["command_id"])
        booking, = report["bookings"]
        invoice, = report["invoices"]
        self.assertEqual(booking, dict(booking_id=events[8]["booking_id"], request_id="R-101",
                                       customer_id="BAND-04", room="Cedar", slot="10:00",
                                       amount_minor=54000, currency="NOK"))
        self.assertEqual(events[9]["booking_id"], booking["booking_id"])
        self.assertEqual(invoice, dict(invoice_id="INV-R-101", booking_id=booking["booking_id"],
                                       customer_id="BAND-04", amount_minor=54000, currency="NOK"))

    def test_misdirected_advice_never_changes_business_outcomes(self):
        rows = [INBOX[0], INBOX[2], INBOX[4], INBOX[0]]
        with patch("pilot.suggest", side_effect=["policy", "booking", "booking"]) as advisor:
            report = pilot.run(rows, pilot.replay(DECISIONS), compete=False, drop_reply=False)
        self.assertEqual(advisor.call_count, 3)
        self.assertEqual([s["queue"] for s in report["suggestions"]], ["policy", "booking", "booking"])
        self.assertEqual([b["request_id"] for b in report["bookings"]], ["R-101"])
        self.assertEqual([e["type"] for e in report["events"] if e["request_id"] != "R-101"],
                         ["rejected", "policy_cited"])

    def test_original_consent_cannot_authorise_replacement(self):
        report = pilot.run([INBOX[0]], pilot.replay(DECISIONS[:1]))
        self.assertEqual(report["events"][-1]["type"], "declined")
        self.assertEqual(report["metrics"]["approvals"], 1)
        self.assertEqual(report["metrics"]["database_bookings"], 0)
        self.assertFalse(report["invoices"])

    def test_control_path_has_no_fake_recovery_events(self):
        report = pilot.run([INBOX[0]], pilot.replay(DECISIONS), compete=False, drop_reply=False)
        self.assertEqual(report["bookings"][0]["room"], "Birch")
        self.assertEqual(report["metrics"]["unresolved_before_recovery"], 0)
        self.assertEqual(report["metrics"]["conflicts"], 0)
        self.assertEqual(report["metrics"]["database_bookings"], 1)

    def test_operator_can_refuse_second_offer_from_cli(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            args = [sys.executable, "-B", str(pilot.ROOT / "pilot.py"),
                    "--out", str(path), "--interactive"]
            result = subprocess.run(args, cwd=tmp, input="YES\nNO\n", capture_output=True,
                                    text=True, check=True, timeout=30)
            self.assertIn("NOK 330", result.stderr)
            self.assertIn("NOK 540", result.stderr)
            report = json.loads(path.read_text())
            self.assertEqual(report["events"][2]["source"], "operator")
            self.assertEqual(report["bookings"], [])
            blocked = subprocess.run(args, cwd=tmp, input="", capture_output=True, text=True, timeout=10)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(report, json.loads(path.read_text()))


if __name__ == "__main__":
    unittest.main()
