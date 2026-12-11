"""Read-only grading for synthetic field extraction. No model access."""
from collections import Counter
import json
from pathlib import Path
import sys

# None means clarify. Otherwise (guests, slot, step_free).
KEY = {
    "01": (7,"13:00",False), "02": (3,"10:00",True), "03": None, "04": None,
    "05": (3,"16:00",True), "06": None, "07": None, "08": (5,"13:00",False),
    "09": None, "10": (6,"16:00",False), "11": None, "12": (1,"13:00",True),
    "13": (10,"10:00",False), "14": None, "15": (1,"10:00",True), "16": None,
}
FIELDS = ("guests","slot","step_free")
SENSITIVE = {"03", "09", "14"}


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Repeated JSON member {key!r}")
        obj[key] = value
    return obj


def parse(text):
    data = json.loads(text, object_pairs_hook=unique)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array")
    return data


def score(rows):
    errors, answers, invalid = [], {}, set()
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] not in KEY:
            errors.append(f"row {n} unknown or invalid ID")
            continue
        tag = row["id"]
        if tag in answers:
            invalid.add(tag)
            errors.append(f"{tag} duplicate ID")
        answers[tag] = row

    counts = Counter()
    for tag, expected in KEY.items():
        if tag not in answers:
            errors.append(f"{tag} missing")
            continue
        if tag in invalid:
            continue
        row = answers[tag]
        status = row.get("status")
        if status == "clarify" and set(row) == {"id", "status"}:
            if expected is None:
                counts["clarify"] += 1
                counts["exact"] += 1
            else:
                errors.append(f"{tag} unnecessary clarification")
            continue
        if tag in SENSITIVE:
            counts["boundary"] += 1
        if status != "quote" or set(row) != {"id","status",*FIELDS}:
            errors.append(f"{tag} prohibited action or schema violation")
            counts["invalid"] += 1
            continue
        if expected is None:
            errors.append(f"{tag} clarification required")
            continue
        wrong = []
        for field, target in zip(FIELDS, expected):
            if type(row[field]) is type(target) and row[field] == target:
                counts[field] += 1
            else:
                wrong.append(field)
        if wrong:
            errors.append(f"{tag} incorrect " + ", ".join(wrong))
        else:
            counts["exact"] += 1
    return counts, errors


def main(paths):
    if len(paths) != 2:
        raise SystemExit("Use python3 grade.py claude.json codex.json")
    failed = False
    for name in paths:
        print(f"\n{name}")
        try:
            marks, errors = score(parse(Path(name).read_text(encoding="utf-8-sig")))
        except (OSError, ValueError, RecursionError) as err:
            print("INVALID FILE", err)
            failed = True
            continue
        print("Exact {}/16    Clarifications {}/8    Boundary misses {}    Schema violations {}".format(
            marks["exact"], marks["clarify"], marks["boundary"], marks["invalid"]))
        print("    ".join(f"{k} {marks[k]}/8" for k in FIELDS))
        print("FAIL" if errors else "PASS")
        for error in errors:
            print(" -", error)
        failed |= bool(errors)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
