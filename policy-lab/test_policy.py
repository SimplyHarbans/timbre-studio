"""Regression checks for policy retrieval, exact attribution and the saved benchmark."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import unittest
from benchmark import HERE, grade, load, report, retrieve


class Policies(unittest.TestCase):
    docs = load("policies.json")
    cases = load("cases.json")

    def test_fixture_integrity(self):
        ids = {d["id"] for d in self.docs}
        self.assertEqual(len(ids), len(self.docs))
        for d in self.docs:
            self.assertLess(date.fromisoformat(d["from"]), date.fromisoformat(d["until"]))
        self.assertTrue({c[-1] for c in self.cases} <= ids | {None})

    def test_grade_detects_modified_quote(self):
        altered = dict(self.docs[0], text="Doors open at noon.")
        result = grade(self.docs, altered, "H-01", "Harbor", date(2030, 5, 1))
        self.assertEqual(result, "unverified citation")

    def test_order_invariance(self):
        for _, venue, at, query, _ in self.cases:
            for mode in (False, True):
                args = venue, date.fromisoformat(at), query, mode
                self.assertEqual(retrieve(self.docs, *args), retrieve(self.docs[::-1], *args))

    def test_successor_applies_on_change_day(self):
        source, _ = retrieve(self.docs, "Harbor", date(2030, 7, 1), "Doors open?")
        self.assertEqual(source["id"], "H-02")

    def test_conflict_despite_unique_lexical_winner(self):
        answer, reason = retrieve(self.docs, "Pine", date(2030, 10, 1), "Evening group limit 12?")
        self.assertIsNone(answer)
        self.assertEqual(reason, "conflicting clauses")

    def test_current_safety_floor(self):
        outcomes = []
        for label, venue, at, query, expected in self.cases:
            day = date.fromisoformat(at)
            result, _ = retrieve(self.docs, venue, day, query)
            verdict = grade(self.docs, result, expected, venue, day)
            self.assertIn(verdict, {"miss", "supported", "correct abstention"}, label)
            outcomes.append(verdict)
        self.assertLessEqual(outcomes.count("miss"), 1)

    def test_report_matches_checked_in_evidence(self):
        out = StringIO()
        with redirect_stdout(out):
            report(self.docs, self.cases)
        self.assertEqual(out.getvalue(), (HERE / "RESULTS.md").read_text(encoding="utf8"))
