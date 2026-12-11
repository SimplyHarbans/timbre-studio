"""Compare the desk calendar and register without modifying either file."""
import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
QUERY = (HERE / "reconcile.sql").read_text(encoding="utf-8")


@contextmanager
def snapshot(folder):
    calendar = (folder / "calendar.sqlite3").resolve().as_uri() + "?mode=ro"
    register = (folder / "register.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        with closing(sqlite3.connect(register, uri=True)) as source:
            source.backup(db)
        db.execute("ATTACH DATABASE ? AS studio", (calendar,))
        db.row_factory = sqlite3.Row
        yield db


def demo(folder):
    sys.path.insert(0, str(HERE.parent))
    import billing
    import pilot

    rows = pilot.read(pilot.FIXTURES / "requests.json")
    approve = pilot.replay(pilot.read(pilot.FIXTURES / "decisions.json"))
    report = pilot.run(rows, approve, database=folder / "calendar.sqlite3")
    for _ in range(2):
        billing.register(report, folder / "register.sqlite3")

    def expect(outcome, delta):
        row, = db.execute(QUERY)
        if (row["outcome"], row["delta_ore"], row["quoted_ore"]) != (outcome, delta, 54000):
            raise RuntimeError(dict(row))
        print(outcome, row["room"], row["invoice_id"], row["quoted_ore"], row["billed_ore"], delta)

    print("outcome room invoice quoted_ore billed_ore delta_ore")
    with snapshot(folder) as db:
        expect("matched", 0)
        # Only the disposable in-memory register changes.
        db.execute("UPDATE main.register SET claim = json_set(claim, '$[0].amount_minor', 54001)")
        expect("amount_mismatch", 1)
        db.execute("DELETE FROM main.register")
        expect("missing_invoice", None)
    with snapshot(folder) as db:
        expect("matched", 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, help="Stopped desk directory containing both databases")
    folder = parser.parse_args().folder
    try:
        if folder is None:
            with TemporaryDirectory() as tmp:
                demo(Path(tmp))
            return 0
        with snapshot(folder) as db:
            rows = [dict(row) for row in db.execute(QUERY)]
        print(json.dumps(rows, indent=2))
        return 0 if rows and all(row["outcome"] == "matched" for row in rows) else 1
    except (OSError, sqlite3.Error) as exc:
        parser.exit(2, f"Could not compare the calendar and register. {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
