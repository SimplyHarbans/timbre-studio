"""Run from the project root with python3 -m routing."""
import argparse
import json
from pathlib import Path
import re

from . import LABELS, _decision, suggest

HERE = Path(__file__).resolve().parent


def recommendations(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected an inbox array")
    output = []
    for row in rows:
        key = row.get("request_id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
            raise ValueError("Invalid request ID")
        output.append({"request_id": key, "queue": suggest(row.get("message"))})
    return output


def evaluate():
    data = json.loads((HERE / "heldout.json").read_text(encoding="utf-8"))
    confusion = {expected: dict.fromkeys(LABELS, 0) for expected in LABELS}
    abstained = 0
    wrong = []
    for expected in LABELS:
        for language, messages in data[expected].items():
            for i, message in enumerate(messages, 1):
                predicted, withheld = _decision(message)
                confusion[expected][predicted] += 1
                abstained += int(withheld)
                if predicted != expected:
                    wrong.append({"case": f"{expected}-{language}-{i}", "queue": predicted})
    total = sum(sum(row.values()) for row in confusion.values())
    return {"cases": total, "correct": total - len(wrong),
            "always_staff_correct": sum(confusion["staff"].values()),
            "abstained": abstained, "actual_by_predicted": confusion, "wrong_routes": wrong}


def main():
    parser = argparse.ArgumentParser(description="Suggest a queue without echoing messages.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("inbox", nargs="?", type=Path)
    source.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    if args.evaluate:
        result = evaluate()
    else:
        path = args.inbox or HERE.parent / "fixtures" / "requests.json"
        try:
            result = recommendations(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            parser.error("Expected a readable JSON array with valid request IDs.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
