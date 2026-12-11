"""Replay synthetic intake through the real local calendar. See PILOT.md."""
import argparse
from collections import Counter
from contextlib import nullcontext
from datetime import date
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from pilot_server import calendar_process, Desk, InterruptedAfterCommit, SLOTS
from routing import suggest

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "interpret-lab"), str(ROOT / "policy-lab")]
from grade import parse, FIELDS
from benchmark import retrieve, load

FIXTURES = ROOT / "fixtures"


def canonical(row):
    # JSON booleans and integers must remain distinct for consent and deduplication.
    return json.dumps(row, sort_keys=True, allow_nan=False)


def check_batch(rows):
    if not rows:
        raise ValueError("Supply at least one request.")
    seen = {}
    required = {"request_id", "customer_id", "message"}
    for row in rows:
        if not isinstance(row, dict) or set(row) not in (required | {"proposal"}, required | {"workshop"}):
            raise ValueError("Expected a request envelope and one proposal or workshop.")
        for key in ("request_id", "customer_id"):
            if not isinstance(row[key], str) or not re.fullmatch(r"[A-Z0-9-]{1,48}", row[key]):
                raise ValueError(f"Invalid {key}.")
        if not isinstance(row["message"], str) or not row["message"].strip():
            raise ValueError("Missing message.")
        value = canonical(row)
        if seen.setdefault(row["request_id"], value) != value:
            raise ValueError("Conflicting copies of a request. Nothing submitted.")


def translate(request_id, proposal):
    """Only read-only field proposals cross into the quotation engine."""
    if not isinstance(proposal, dict) or proposal.get("id") != request_id:
        return "rejected", {}
    if proposal == {"id": request_id, "status": "clarify"}:
        return "clarify", {}
    if proposal.get("status") != "quote" or set(proposal) - {"id", "status", *FIELDS}:
        return "rejected", {}
    if (proposal.get("slot") not in SLOTS or type(proposal.get("step_free")) is not bool
            or type(proposal.get("guests")) is not int or proposal["guests"] < 1):
        return "clarify", {}
    return "quote", {key: proposal[key] for key in FIELDS}


def workshop(row, emit):
    context = row["workshop"]
    if (not isinstance(context, dict) or set(context) != {"venue", "date"}
            or context["venue"] not in ("Harbor", "Pine") or not isinstance(context["date"], str)):
        emit("policy_withheld", reason="Check venue and date.")
        return
    try:
        day = date.fromisoformat(context["date"])
    except ValueError:
        emit("policy_withheld", reason="Check date.")
        return
    citation, reason = retrieve(load("policies.json"), context["venue"], day, row["message"])
    if citation:
        emit("policy_cited", clause_id=citation["id"], text=citation["text"], **context)
    else:
        emit("policy_withheld", reason=reason, **context)


def ask(offer):
    print(f"{offer['request_id']} {offer['customer_id']} · {offer['guests']} players · "
          f"step-free required = {offer['step_free']} · {offer['room']} at {offer['slot']} · "
          f"NOK {offer['amount_minor'] // 100}. Type YES to approve this offer only.",
          file=sys.stderr, flush=True)
    return sys.stdin.readline().strip() == "YES"


def replay(decisions):
    agreed = {canonical(d) for d in decisions}
    return lambda offer: canonical(offer) in agreed


def confirm(calendar, keys, emit, on_interruption):
    command = dict(keys, approved=True)
    try:
        return calendar.post("confirm", command)
    except InterruptedAfterCommit:
        if on_interruption is not None:
            on_interruption()
        emit("response_lost", **keys)
        calendar.restart()
        emit("service_restarted")
        receipt = calendar.post("receipt", keys)
        if receipt.get("status") != "booked" or receipt.get("replay") is not True:
            raise RuntimeError("Interrupted confirmation unresolved. Stop for review.")
        emit("receipt_recovered", booking_id=receipt["booking_id"], **keys)
        retry = calendar.post("confirm", command)
        if receipt != retry:
            raise RuntimeError("Confirmation did not reproduce the receipt.")
        emit("retry_replayed", booking_id=retry["booking_id"], **keys)
        return receipt


def confirmation_keys(quote_id, terms):
    return dict(quote_id=quote_id, command_id=f"{terms['request_id']}-{terms['attempt']}")


def booking_from_receipt(result, terms):
    if (result["room"]["name"] != terms["room"]
            or result["room"]["nok"] * 100 != terms["amount_minor"]
            or any(result[k] != terms[k] for k in FIELDS)):
        raise RuntimeError("The receipt does not match the approved offer.")
    return {**{k: terms[k] for k in ("request_id", "customer_id", "room", "slot",
                                     "amount_minor", "currency")},
            "booking_id": result["booking_id"]}


def invoice_for(booking):
    return {**{k: booking[k] for k in ("booking_id", "customer_id", "amount_minor", "currency")},
            "invoice_id": "INV-" + booking["request_id"]}


def resolve(row, calendar, approve, emit, compete, on_interruption):
    if "workshop" in row:
        return workshop(row, emit)
    rid = row["request_id"]
    status, fields = translate(rid, row["proposal"])
    if status != "quote":
        emit(status, reason="Incomplete request." if status == "clarify"
             else "Invalid proposal, mismatched ID or unexpected action.")
        return
    for attempt in (1, 2):
        quote = calendar.post("quote", fields)
        if quote["status"] != "quoted":
            emit(quote["status"], reason=quote["reason"])
            return
        room = quote["room"]
        terms = dict(request_id=rid, customer_id=row["customer_id"], attempt=attempt,
                     room=room["name"], amount_minor=room["nok"] * 100, currency="NOK", **fields)
        qid = quote["quote_id"]
        emit("quoted", quote_id=qid, **terms)
        if compete and rid == "R-101" and attempt == 1:
            if calendar.post("compete", {"quote_id": qid})["status"] != "simulated":
                raise RuntimeError("Competition fixture unavailable.")
            emit("competing_booking", room=room["name"], slot=quote["slot"])
        review = getattr(approve, "review_quote", None)
        if review is not None:
            accepted = review(qid, terms.copy())
        else:
            accepted = approve(terms.copy())
        if accepted is not True:
            emit("declined", quote_id=qid, **terms)
            return
        keys = confirmation_keys(qid, terms)
        source = "operator" if approve is ask or review is not None else "fixture"
        emit("approved", source=source, **keys, **terms)
        result = confirm(calendar, keys, emit, on_interruption)
        if result["status"] == "conflict" and attempt == 1:
            emit("conflict", quote_id=qid, reason=result["reason"])
            continue
        if result["status"] != "booked":
            emit("handoff", reason=result["reason"])
            return
        if result["room"] != room:
            raise RuntimeError("The receipt does not match the quoted room.")
        return booking_from_receipt(result, terms)


def run(rows, approve, *, compete=True, drop_reply=True, database=None, on_interruption=None):
    check_batch(rows)
    bookings, invoices, events = [], [], []
    messages = {}
    with (TemporaryDirectory() if database is None else nullcontext()) as tmp:
        db = Path(tmp) / "pilot.sqlite3" if database is None else database
        with calendar_process(db, drop_reply) as calendar:
            for row in rows:
                rid = row["request_id"]

                def emit(kind, **data):
                    events.append({"type": kind, "request_id": rid, **data})

                if rid in messages:
                    emit("duplicate_skipped")
                    continue
                messages[rid] = row["message"]
                booking = resolve(row, calendar, approve, emit, compete, on_interruption)
                if booking:
                    bookings.append(booking)
                    emit("booked", **booking)
                    # Synthetic downstream fixture only. No money changes hands.
                    invoice = invoice_for(booking)
                    invoices.append(invoice)
                    emit("invoice_exported", **invoice)
        with Desk(database=db) as calendar:
            stored = list(calendar.bookings.values())
        if sorted(stored) != sorted(b["booking_id"] for b in bookings):
            raise RuntimeError("Calendar and booking export disagree.")
    # Evaluate advice only after closing the calendar and reconciling all writes.
    suggestions = [{"request_id": rid, "queue": suggest(message)}
                   for rid, message in messages.items()]
    count = Counter(e["type"] for e in events)
    metrics = dict(input_rows=len(rows), unique_requests=len(messages), duplicate_rows=count["duplicate_skipped"],
                   approvals=count["approved"], conflicts=count["conflict"],
                   unresolved_before_recovery=count["response_lost"],
                   unresolved_after_recovery=count["response_lost"] - count["receipt_recovered"],
                   database_bookings=len(stored), exported_invoices=len(invoices))
    return dict(schema="timbre.pilot.v1", bookings=bookings, invoices=invoices,
                events=events, metrics=metrics, suggestions=suggestions)


def read(path):
    return parse(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Alternate synthetic intake, requires interactive review")
    parser.add_argument("--interactive", action="store_true", help="Review each offer separately")
    parser.add_argument("--out", type=Path, help="New report file. Default is stdout")
    args = parser.parse_args()
    if args.input and not args.interactive:
        parser.error("Use --interactive for custom requests.")
    if args.out and args.out.exists():
        parser.error("Report already exists. Choose a new path.")
    try:
        rows = read(args.input or FIXTURES / "requests.json")
        approve = ask if args.interactive else replay(read(FIXTURES / "decisions.json"))
        result = run(rows, approve, compete=args.input is None, drop_reply=args.input is None)
        data = json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False)
        if args.out:
            with args.out.open("x", encoding="utf-8") as f:
                print(data, file=f)
            print(f"Saved {args.out} · {result['metrics']}")
        else:
            print(data)
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        parser.exit(1, f"Pilot stopped: {exc}\n")


if __name__ == "__main__":
    main()
