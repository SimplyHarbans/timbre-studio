"""Receive a synthetic pilot report into a local SQLite invoice register."""
import argparse
import json
from pathlib import Path
import sqlite3
from . import register, unique_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--db", required=True, type=Path, help="Dedicated SQLite register file")
    args = parser.parse_args()
    try:
        data = json.loads(args.report.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_json)
        summary = register(data, args.db)
    except (ValueError, OSError, sqlite3.Error, RecursionError) as exc:
        print(json.dumps(dict(status="rejected", added=0, replayed=0, added_minor=0,
                              total=None, currency="NOK", reason=str(exc))))
        return 1
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
