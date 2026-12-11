"""Run a synthetic shift through two trusted local checkers and a disposable invoice register."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
PYTHON = [sys.executable, "-B"]
CHECKS = {"consent", "booking", "recovery", "billing", "routing", "metrics"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run_json(name, command, expected_exit=0):
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=45)
    require(proc.returncode == expected_exit,
            f"{name} exited {proc.returncode}, expected {expected_exit}. {proc.stderr.strip()[:300]}")
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as error:
        raise ValueError(f"{name} returned no valid JSON. {proc.stderr.strip()[:300]}") from error
    require(isinstance(result, dict), f"{name} must return a JSON object.")
    return result


def expect(name, row, **fields):
    for key, value in fields.items():
        require(type(row.get(key)) is type(value) and row[key] == value,
                f"{name} expected {key}={value!r}, got {row.get(key)!r}.")


def verify(reconcile, acceptance, folder):
    report = run_json("pilot", [*PYTHON, "pilot.py"])
    booking, = report["bookings"]
    invoice, = report["invoices"]
    expect("booking", booking, currency="NOK", amount_minor=54000, room="Cedar")
    expect("invoice", invoice, currency="NOK", amount_minor=54000, booking_id=booking["booking_id"])
    original = folder / "original.json"
    altered = folder / "altered.json"
    original.write_text(json.dumps(report), encoding="utf-8")
    invoice["amount_minor"] += 1
    altered.write_text(json.dumps(report), encoding="utf-8")

    for path, changed in [(original, False), (altered, True)]:
        exit_code = 1 if changed else 0
        result = run_json("reconciliation", ["node", reconcile, path], exit_code)
        exceptions = [{"booking_id": booking["booking_id"], "issues": ["amount_mismatch"]}]
        expect("reconciliation", result, status="review" if changed else "matched",
               currency="NOK", bookings=1, invoices=1, matched=0 if changed else 1,
               matched_minor=0 if changed else 54000, exceptions=exceptions if changed else [])
        result = run_json("acceptance", [*PYTHON, acceptance, path], exit_code)
        expect("acceptance", result, passed=not changed)
        require(set(result["checks"]) == CHECKS, "Unexpected acceptance checks.")
        for key, check in result["checks"].items():
            expect(key, check, status="failed" if changed and key == "billing" else "passed")

    db = folder / "register.sqlite3"

    def receive(path, expected_exit=0):
        return run_json("billing", [*PYTHON, "-m", "billing", path, "--db", db], expected_exit)

    expect("first import", receive(original), status="accepted", added=1, replayed=0,
           currency="NOK", total=1, added_minor=54000)
    # Replay after rejection to check that the original claim is still intact.
    rejected = receive(altered, 1)
    expect("altered import", rejected, status="rejected", added=0, replayed=0, added_minor=0)
    require("amount_minor" in rejected["reason"], "Expected rejection of the changed amount.")
    expect("replay", receive(original), status="accepted", added=0, replayed=1,
           currency="NOK", total=1, added_minor=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="Both paths are executed as local code. Use only reviewed sources you trust.")
    parser.add_argument("--reconcile", required=True, type=Path, help="Path to reconcile.ts")
    parser.add_argument("--acceptance", required=True, type=Path, help="Path to check_pilot.py")
    args = parser.parse_args()
    if not args.reconcile.is_file() or not args.acceptance.is_file():
        parser.error("Both checker paths must name existing local files.")
    try:
        with TemporaryDirectory() as tmp:
            verify(args.reconcile.resolve(), args.acceptance.resolve(), Path(tmp))
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Shift verification failed. {error}\n")
    print("PASS  1 Cedar booking matched 1 invoice for NOK 540.00. All 6 acceptance checks passed.")
    print("PASS  Reconciliation, acceptance and billing rejected the extra NOK 0.01.")
    print("PASS  Billing added 1 invoice, replayed 1 and retained 1.")


if __name__ == "__main__":
    main()
