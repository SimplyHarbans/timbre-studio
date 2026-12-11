"""Optional local tour. Run python3 -B verify_portfolio.py in timbre-studio.

Requires Python 3.11+, Node 24+, JDK 17+ and trusted sibling checkouts named
below. Runs their local code, without installing packages or downloading files.
All generated reports, billing records and compiled classes are temporary.
"""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify_shift import expect, require, run_json, verify

PARENT = Path(__file__).resolve().parent.parent
CHECKERS = PARENT / "timbre-acceptance"
INVOICES = PARENT / "timbre-invoice-review"
OUTCOMES = PARENT / "submission-outcomes"
PROPOSALS = PARENT / "studio-schedule-review"
CALENDAR = PARENT / "room-conflict-checker"
CACHE = PARENT / "room-availability-cache"
OUTLINES = PARENT / "room-outline-validator"


def run(repo, *command, code=0):
    result = subprocess.run(command, cwd=repo, stdin=subprocess.DEVNULL, capture_output=True,
                            encoding="utf-8", timeout=45)
    require(result.returncode == code,
            f"{repo.name} returned {result.returncode}, expected {code}. {result.stderr[:300]}")
    return result


def shift(tmp):
    # Reuse the real cross-project drill. Its unmodified export is the shared input.
    verify((INVOICES / "reconcile.ts").resolve(), CHECKERS / "check_pilot.py", tmp)
    report = tmp / "original.json"
    print("PASS  One synthetic shift. Six acceptance checks, one NOK 540 invoice and a safe replay.")
    print("PASS  The Python and TypeScript checks and invoice register rejected NOK 0.01 extra.")
    counts = run_json("outcomes", ["node", OUTCOMES / "app/review.cjs", report])
    expect("outcomes", counts, status="matched", activity=3, distinctBookings=1,
           counts={"booked": 1, "receipt_recovered": 1, "retry_replayed": 1})
    print("PASS  Three activity records describe one booking.")

    # Exercise the React app's pure proposal module without starting a web server.
    script = """
        import {readFileSync} from 'node:fs';
        import {randomUUID} from 'node:crypto';
        import assert from 'node:assert/strict';
        import {readSnapshot, proposalLine} from './src/timbre-review.js';
        const source = JSON.parse(readFileSync(process.argv[1], 'utf8'));
        const snapshot = readSnapshot(source);
        const [booking] = snapshot.bookings;
        const id = randomUUID();
        assert.throws(() => proposalLine(snapshot, booking, 'Birch', '10:00', id), /occupied/);
        const draft = proposalLine(snapshot, booking, 'Cedar', '13:00', id);
        assert.deepEqual(draft.split('\\t'), ['timbre-change-v1', id, source.bookings[0].booking_id,
            'R-101', 'Cedar', '10:00', '54000', 'Cedar', '13:00']);
        assert.equal(source.bookings[0].slot, '10:00');
    """
    run(PROPOSALS, "node", "--input-type=module", "-e", script, report)
    print("PASS  Occupied Birch rejected. Cedar at 13:00 drafted only. No approval or move.")


def studies(tmp):
    print("Separate examples using fictional schedules and floor plans")
    # Invoke the JDK compiler directly. No Maven dependencies or annotation processors.
    compiler = ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                "-encoding", "UTF-8", "-d", tmp]
    java = ["java", "-Dfile.encoding=UTF-8", "-cp", tmp]
    run(CALENDAR, *compiler, "src/main/java/Schedule.java", "src/main/java/RoomReview.java")
    clash = run(CALENDAR, *java, "RoomReview", "examples/clash.tsv", code=1)
    require("A-07 (line 3) and C-09 (line 5) overlap" in clash.stderr, "Wrong overlap witness.")
    replies = []
    for name in ("before", "after"):
        answer = run(CALENDAR, *java, "RoomReview", f"examples/{name}.tsv",
                     "Birch", "2026-09-18T08:00:00Z", "60")
        path = tmp / f"{name}.tsv"
        path.write_text(answer.stdout, encoding="utf-8")
        replies.append(path)
    lines = run(CACHE, "node", "desk.js", *replies).stdout.splitlines()
    require(len(lines) == 4 and "Revision 12 arrived (accepted)" in lines[1]
            and "revision 11 arrived (ignored)" in lines[2] and "Occupied" in lines[2]
            and "Unknown" in lines[3], "Unexpected delayed reply or expiry.")
    print("PASS  Birch overlap found. Java to JavaScript replay kept occupied, then expired to unknown.")

    base = "src/main/java/com/kadme/test/"
    run(OUTLINES, *compiler, base + "model/Point.java", base + "util/CheckIfIntersect.java",
        base + "util/RoomOutline.java", base + "util/VenueReview.java")
    reviewer = [*java, "com.kadme.test.util.VenueReview"]
    crossed = run(OUTLINES, *reviewer, "examples/crossed.tsv", code=1)
    ordered = run(OUTLINES, *reviewer, "examples/ordered.tsv")
    require("A to C and D to B" in crossed.stdout and "Simple boundary" in ordered.stdout,
            "Unexpected wall review.")
    print("PASS  Walls A to C and D to B intersect. The ordered outline passed.")


def main():
    missing = [repo.name for repo in (CHECKERS, INVOICES, OUTCOMES, PROPOSALS,
                                       CALENDAR, CACHE, OUTLINES) if not repo.is_dir()]
    require(not missing, "Missing sibling checkouts: " + ", ".join(missing))
    with TemporaryDirectory() as directory:
        shift(Path(directory))
        studies(Path(directory))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Portfolio verification failed. {exc}")
