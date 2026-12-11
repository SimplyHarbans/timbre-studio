"""Verify receiver behavior with the producer's actual end-to-end export."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from . import register, unique_json

ROOT = Path(__file__).resolve().parents[1]


def other(report):
    """A second synthetic claim with disjoint invoice, request and approval IDs."""
    doc = deepcopy(report)
    for collection in ("bookings", "invoices", "events"):
        for row in doc[collection]:
            for key in ("request_id", "quote_id", "command_id", "booking_id", "invoice_id"):
                if key in row:
                    row[key] = "ALT-" + row[key]
    return doc


def combine(first, second):
    return {"schema": first["schema"], **{
        key: first[key] + second[key] for key in ("bookings", "invoices", "events")
    }}


class RegisterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(subprocess.check_output([sys.executable, "-B", "pilot.py"],
                                                        cwd=ROOT, timeout=20))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "register.sqlite3"
        self.doc = deepcopy(self.report)

    def test_two_independent_cli_calls(self):
        report = self.db.with_suffix(".json")
        report.write_text(json.dumps(self.doc))
        cmd = [sys.executable, "-B", "-m", "billing", str(report), "--db", str(self.db)]
        first, retry = [json.loads(subprocess.check_output(cmd, cwd=ROOT, timeout=10))
                        for _ in range(2)]
        self.assertEqual(first, dict(status="accepted", added=1, replayed=0, total=1,
                                     currency="NOK", added_minor=54000))
        self.assertEqual(retry, dict(first, added=0, replayed=1, added_minor=0))

    def test_mixed_batch_adds_only_new_invoice(self):
        register(self.doc, self.db)
        result = register(combine(other(self.doc), self.doc), self.db)
        self.assertEqual((result["added"], result["replayed"], result["total"]), (1, 1, 2))
        self.assertEqual(result["added_minor"], 54000)

    def test_changed_existing_claim_rolls_back_first_insert(self):
        register(self.doc, self.db)
        for key in ("invoices", "events"):
            for row in self.doc[key]:
                if "invoice_id" in row:
                    row["invoice_id"] = "INV-CHANGED"
        with self.assertRaises(ValueError):
            register(combine(other(self.report), self.doc), self.db)
        self.assertEqual(register(self.report, self.db)["total"], 1)

    def test_changed_amount_even_with_internally_consistent_paperwork(self):
        register(self.report, self.db)
        for key in ("invoices", "bookings", "events"):
            for row in self.doc[key]:
                if row.get("amount_minor") == 54000:
                    row["amount_minor"] = 54001
        with self.assertRaisesRegex(ValueError, "changed"):
            register(self.doc, self.db)

    def test_discrepancies_are_not_partially_accepted(self):
        for field, value in (("customer_id", "OTHER"), ("currency", "USD"),
                             ("booking_id", "orphan"), ("amount_minor", 54001),
                             ("amount_minor", 54000.0), ("amount_minor", True)):
            with self.subTest(field=field, value=value):
                self.doc = deepcopy(self.report)
                self.doc["invoices"][0][field] = value
                with self.assertRaises(ValueError):
                    register(combine(other(self.report), self.doc), self.db)
                self.assertFalse(self.db.exists())

    def test_missing_duplicate_and_unknown_approval(self):
        for fault in ("missing", "duplicate", "unknown_id", "unknown_source", "changed", "early"):
            doc = deepcopy(self.report)
            events = doc["events"]
            idx = max(i for i, e in enumerate(events) if e["type"] == "approved")
            if fault == "missing":
                events.pop(idx)
            elif fault == "duplicate":
                events.insert(idx, events[idx])
            elif fault == "unknown_id":
                events[idx]["quote_id"] = "other"
            elif fault == "unknown_source":
                events[idx]["source"] = "model"
            elif fault == "changed":
                events[idx]["amount_minor"] = 33000
            else:
                events.insert(0, events.pop(idx))
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                register(doc, self.db)

    def test_missing_and_duplicate_rows(self):
        for key in ("bookings", "invoices"):
            for copies in (0, 2):
                with self.subTest(key=key, copies=copies), self.assertRaises(ValueError):
                    register(dict(self.doc, **{key: self.doc[key] * copies}), self.db)

    def test_receipt_and_retry_must_match_the_approved_command_and_booking(self):
        for kind, key in (("approved", "command_id"), ("response_lost", "quote_id"),
                          ("receipt_recovered", "booking_id"), ("retry_replayed", "booking_id"),
                          ("retry_replayed", "command_id")):
            doc = deepcopy(self.report)
            row = next(e for e in reversed(doc["events"]) if e["type"] == kind)
            row[key] = "OTHER"
            with self.subTest(kind=kind, key=key), self.assertRaisesRegex(ValueError, key):
                register(doc, self.db)
            self.assertFalse(self.db.exists())

    def test_interrupted_confirmation_requires_a_complete_ordered_trail(self):
        events = self.doc["events"]
        start = next(i for i, e in enumerate(events) if e["type"] == "response_lost")
        trail = events[start:start + 4]
        for replacement in ([], trail[1:], trail[:-1], trail[::-1], trail * 2):
            changed = events[:start] + replacement + events[start + 4:]
            with self.subTest(trail=replacement), self.assertRaises(ValueError):
                register(dict(self.doc, events=changed), self.db)
            self.assertFalse(self.db.exists())

    def test_direct_confirmation_needs_no_recovery_events(self):
        import pilot
        rows = pilot.read(pilot.FIXTURES / "requests.json")
        approve = pilot.replay(pilot.read(pilot.FIXTURES / "decisions.json"))
        direct = pilot.run(rows, approve, drop_reply=False)
        self.assertEqual(direct["metrics"]["unresolved_before_recovery"], 0)
        self.assertEqual(register(direct, self.db)["added_minor"], 54000)

    def test_foreign_database_stays_untouched(self):
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        db.execute("CREATE TABLE another_application(id INTEGER)")
        with self.assertRaisesRegex(ValueError, "Wrong database"):
            register(self.doc, self.db)
        self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("another_application",)])

    def test_duplicate_json_fields_are_invalid(self):
        with self.assertRaises(ValueError):
            json.loads('{"amount_minor":500,"amount_minor":400}', object_pairs_hook=unique_json)


if __name__ == "__main__":
    unittest.main()
