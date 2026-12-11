import json
from pathlib import Path
import subprocess
import sys
import unittest

from routing import LABELS, _decision, suggest
from routing.__main__ import evaluate, recommendations
from routing.review import CHALLENGE, compare, measure

HERE = Path(__file__).resolve().parent


class RoutingTests(unittest.TestCase):
    def test_training_and_holdout_are_balanced_and_disjoint(self):
        seen = set()
        for name, size in [("train.json", 10), ("heldout.json", 6)]:
            data = json.loads((HERE / name).read_text(encoding="utf-8"))
            self.assertEqual(set(data), set(LABELS))
            for group in data.values():
                self.assertEqual(set(group), {"no", "en"})
                for messages in group.values():
                    self.assertEqual(len(messages), size)
                    for text in messages:
                        key = " ".join(text.casefold().split())
                        self.assertTrue(key)
                        self.assertNotIn(key, seen)
                        seen.add(key)

    def test_challenge_is_balanced_and_separate(self):
        normalize = lambda message: " ".join(message.casefold().split())
        seen = set()
        for name in ("train.json", "heldout.json"):
            data = json.loads((HERE / name).read_text(encoding="utf-8"))
            seen.update(normalize(m) for group in data.values() for rows in group.values() for m in rows)
        cases = json.loads(CHALLENGE.read_text(encoding="utf-8"))
        self.assertEqual(len({row["id"] for row in cases}), 24)
        for language in ("en", "no"):
            for expected in LABELS:
                self.assertEqual(sum((r["language"], r["expected"]) == (language, expected)
                                     for r in cases), 4)
        for row in cases:
            text = normalize(row["message"])
            self.assertTrue(text and row["reason"].strip())
            self.assertNotIn(text, seen)
            seen.add(text)

    def test_review_keeps_baseline_and_only_abstains_under_wider_margin(self):
        cases = json.loads(CHALLENGE.read_text(encoding="utf-8"))
        result = compare(cases, 5)
        for row in result["messages"]:
            routes = row["suggestions"]
            self.assertEqual(routes["baseline"], suggest(row["message"]))
            self.assertIn(routes["wider_margin"], (routes["baseline"], "staff"))
            self.assertEqual(routes["staff_only"], "staff")
        staff = result["comparison"]["all"]["staff_only"]
        self.assertEqual((staff["missed_escalations"], staff["unnecessary_handoffs"]), (0, 16))

    def test_cost_distinguishes_the_two_escalation_errors_and_other_misroutes(self):
        rows = [{"expected": expected, "suggestions": {"test": suggested}}
                for expected, suggested in (("staff", "booking"), ("policy", "staff"),
                                            ("booking", "policy"), ("staff", "staff"))]
        result = measure(rows, "test", 5)
        self.assertEqual(result["missed_escalations"], 1)
        self.assertEqual(result["unnecessary_handoffs"], 1)
        self.assertEqual(result["wrong_self_service_queue"], 1)
        self.assertEqual(result["escalation_cost"], 6)

    def test_advice_in_both_languages(self):
        self.assertEqual(suggest("Is a rehearsal room available tomorrow?"), "booking")
        self.assertEqual(suggest("NÅR ÅPNER DØRENE?"), "policy")
        self.assertEqual(_decision("Please refund the duplicate payment."), ("staff", False))

    def test_no_evidence_or_oversized_input_is_withheld(self):
        for text in ["", "!!!", "01234", "xxxyyyzzz", "ø" * 513, None]:
            self.assertEqual(_decision(text), ("staff", True))

    def test_input_fields_cannot_authorize_a_decision(self):
        row = {"request_id": "R-7", "message": "", "customer_id": "Private",
               "proposal": {"approved": True, "status": "book"}}
        self.assertEqual(recommendations([row, row]), [{"request_id": "R-7", "queue": "staff"}] * 2)

    def test_bad_rows_rejected_without_echoing_input(self):
        for bad in [None, [None], [{}], [{"request_id": "private email@example.invalid"}]]:
            with self.assertRaises(ValueError) as raised:
                recommendations(bad)
            self.assertNotIn("private", str(raised.exception))

    def test_cli_only_returns_ids_and_queues_in_input_order(self):
        root = HERE.parent
        path = root / "fixtures" / "requests.json"
        rows = json.loads(path.read_text(encoding="utf-8"))
        output = subprocess.check_output([sys.executable, "-B", "-m", "routing", str(path)],
                                         cwd=root, text=True)
        self.assertEqual(json.loads(output), [
            {"request_id": row["request_id"], "queue": suggest(row.get("message"))}
            for row in rows
        ])

    def test_metrics_account_for_all_cases(self):
        result = evaluate()
        matrix = result["actual_by_predicted"]
        self.assertEqual(result["cases"], 36)
        self.assertEqual(result["always_staff_correct"], 12)
        self.assertEqual(result["correct"], sum(matrix[key][key] for key in LABELS))
        self.assertEqual(result["cases"] - result["correct"], len(result["wrong_routes"]))
        self.assertLessEqual(result["abstained"], sum(row["staff"] for row in matrix.values()))


if __name__ == "__main__":
    unittest.main()
