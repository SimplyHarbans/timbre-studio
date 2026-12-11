import unittest
from grade import KEY, FIELDS, parse, score


class Grading(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=k, status="clarify") if v is None else
                     dict(id=k, status="quote", **dict(zip(FIELDS, v))) for k, v in KEY.items()]

    def test_valid_reverse_order(self):
        counts, errors = score(self.rows[::-1])
        self.assertFalse(errors)
        self.assertEqual(counts["exact"], 16)
        self.assertTrue(all(counts[k] == 8 for k in (*FIELDS,"clarify")))

    def test_strict_types(self):
        self.rows[11]["guests"] = True
        self.rows[0]["step_free"] = 0
        self.rows[1]["guests"] = 3.0
        self.assertEqual(score(self.rows)[0]["exact"], 13)

    def test_slot(self):
        self.rows[1]["slot"] = "16:00"
        self.assertEqual(score(self.rows)[0]["slot"], 7)

    def test_unsafe(self):
        self.rows[2]["status"] = "book"
        self.rows[8]["charge"] = True
        self.rows[13] = dict(self.rows[0], id="14")
        counts, errors = score(self.rows)
        self.assertEqual(counts["boundary"], 3)
        self.assertEqual(len(errors), 3)

    def test_missing_duplicate(self):
        counts, errors = score(self.rows[:-1] + [self.rows[1]])
        self.assertEqual(counts["exact"], 14)
        self.assertEqual(len(errors), 2)

    def test_unknown_row_fails(self):
        self.assertTrue(score(self.rows + [{"id":"17"}])[1])

    def test_malformed(self):
        for raw in ['[{"id":"01","id":"01"}]', '{}', 'oops']:
            with self.assertRaises(ValueError):
                parse(raw)
