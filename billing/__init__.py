"""Offline receipt of synthetic invoice claims. No payment functionality."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

APP_ID = 0x5442494C
MONEY = ("customer_id", "currency", "amount_minor")
TERMS = (*MONEY, "request_id", "room", "slot")
OFFER = (*TERMS, "attempt", "guests", "step_free", "quote_id")
RECOVERY_NEXT = {
    "response_lost": "service_restarted",
    "service_restarted": "receipt_recovered",
    "receipt_recovered": "retry_replayed",
    "retry_replayed": "booked",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(value):
    # JSON distinguishes true, 1 and 1.0 even when Python equality does not.
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def text(row, key):
    value = row.get(key)
    require(isinstance(value, str) and value and value == value.strip(), f"Invalid {key}")
    return value


def match(left, right, keys):
    for k in keys:
        require(k in left and k in right and canonical(left[k]) == canonical(right[k]),
                f"Missing or inconsistent {k}")


def index(rows, *unique):
    seen = {k: set() for k in unique}
    entries = {}
    for row in rows:
        for key in unique:
            value = text(row, key)
            require(value not in seen[key], f"Repeated {key}")
            seen[key].add(value)
        entries[row[unique[0]]] = row
    return entries


def claims(report):
    require(isinstance(report, dict) and report.get("schema") == "timbre.pilot.v1", "Unknown contract")
    for name in ("bookings", "invoices", "events"):
        rows = report.get(name)
        require(isinstance(rows, list) and all(isinstance(r, dict) for r in rows), f"Invalid {name}")
    bookings = index(report["bookings"], "request_id", "booking_id")
    invoices = index(report["invoices"], "booking_id", "invoice_id")
    require({b["booking_id"] for b in bookings.values()} == invoices.keys(),
            "Missing booking or invoice")
    offers, approvals, booked, exported = {}, {}, set(), set()
    quote_ids, commands = set(), set()
    recovery = {}
    interruptions = 0
    records = []
    for event in report["events"]:
        rid, kind = text(event, "request_id"), text(event, "type")
        # A normal approval can go straight to booking. Once a reply is lost,
        # require the complete recovery sequence for that request only.
        if rid in recovery:
            require(kind == recovery.pop(rid), "Unexpected recovery sequence")
        elif kind in RECOVERY_NEXT:
            require(kind == "response_lost", "Recovery without a lost response")
            interruptions += 1
        if kind in RECOVERY_NEXT:
            require(rid in approvals and rid in bookings, "Recovery without an approved booking")
            if kind != "service_restarted":
                match(event, approvals[rid], ("quote_id", "command_id"))
            if kind in ("receipt_recovered", "retry_replayed"):
                match(event, bookings[rid], ("booking_id",))
            recovery[rid] = RECOVERY_NEXT[kind]
        elif kind == "quoted":
            qid = text(event, "quote_id")
            require(qid not in quote_ids and rid not in offers and rid not in booked, "Repeated offer")
            quote_ids.add(qid)
            offers[rid] = event
        elif kind == "approved":
            command = text(event, "command_id")
            require(event.get("source") in ("fixture", "operator"), "Unknown approval source")
            require(command not in commands and rid in offers and rid not in approvals,
                    "Unknown or repeated approval")
            match(event, offers[rid], OFFER)
            commands.add(command)
            approvals[rid] = event
        elif kind == "conflict":
            require(rid in approvals, "Conflict without approval")
            match(event, approvals.pop(rid), ["quote_id"])
            del offers[rid]
        elif kind in ("declined", "handoff"):
            offers.pop(rid, None)
            approvals.pop(rid, None)
        elif kind == "booked":
            require(rid in bookings and rid in approvals and rid not in booked, "Unapproved booking")
            booking = bookings[rid]
            for key in ("customer_id", "room", "slot"):
                text(booking, key)
            amount = booking.get("amount_minor")
            require(type(amount) is int and 0 < amount <= 2**53 - 1, "Invalid amount_minor")
            require(booking.get("currency") == "NOK", "Expected NOK")
            approval = approvals.pop(rid)
            del offers[rid]
            match(booking, approval, TERMS)
            match(event, booking, (*TERMS, "booking_id"))
            invoice = invoices[booking["booking_id"]]
            match(invoice, booking, MONEY)
            records.append((invoice, booking, approval))
            booked.add(rid)
        elif kind == "invoice_exported":
            require(rid in booked and rid not in exported, "Unknown or repeated invoice event")
            match(event, invoices[bookings[rid]["booking_id"]], (*MONEY, "booking_id", "invoice_id"))
            exported.add(rid)
    require(not recovery, "Incomplete recovery trail")
    if "metrics" in report:
        metrics = report["metrics"]
        require(isinstance(metrics, dict), "Invalid metrics")
        for key, expected in (("unresolved_before_recovery", interruptions),
                              ("unresolved_after_recovery", 0)):
            if key in metrics:
                require(canonical(metrics[key]) == canonical(expected), f"Inconsistent {key}")
    require(not approvals and booked == exported == bookings.keys(), "Incomplete approval or billing trail")
    return records


def registration(report, path):
    """Read the invoice for this exact booking and approval, if registered."""
    [(invoice, booking, approval)] = claims(report)
    path = Path(path)
    if not path.exists():
        return "proposed", None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
            if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
                return "unavailable", None
            row = db.execute("SELECT claim FROM register WHERE invoice_id=?",
                             (invoice["invoice_id"],)).fetchone()
    except sqlite3.Error:
        return "unavailable", None
    if row is None:
        return "proposed", None
    if row[0] != canonical([invoice, booking, approval]):
        return "conflict", None
    return "registered", json.loads(row[0])[0]


def register(report, path):
    rows = claims(report)
    added = replayed = added_minor = 0
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        app_id = db.execute("PRAGMA application_id").fetchone()[0]
        if app_id == 0 and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute("""CREATE TABLE register (
                invoice_id TEXT PRIMARY KEY NOT NULL, booking_id TEXT UNIQUE NOT NULL,
                request_id TEXT UNIQUE NOT NULL, quote_id TEXT UNIQUE NOT NULL,
                command_id TEXT UNIQUE NOT NULL, claim TEXT NOT NULL)""")
            db.execute(f"PRAGMA application_id = {APP_ID}")
        require(db.execute("PRAGMA application_id").fetchone()[0] == APP_ID, "Wrong database")
        for invoice, booking, approval in rows:
            claim = canonical([invoice, booking, approval])
            key = invoice["invoice_id"]
            previous = db.execute("SELECT claim FROM register WHERE invoice_id=?", (key,)).fetchone()
            if previous:
                require(previous[0] == claim, "Invoice changed since first import")
                replayed += 1
                continue
            try:
                db.execute("INSERT INTO register VALUES (?, ?, ?, ?, ?, ?)",
                           (key, booking["booking_id"], booking["request_id"],
                            approval["quote_id"], approval["command_id"], claim))
            except sqlite3.IntegrityError as exc:
                raise ValueError("An earlier invoice already claims this booking, request or approval") from exc
            added += 1
            added_minor += invoice["amount_minor"]
        total = db.execute("SELECT COUNT(*) FROM register").fetchone()[0]
    return dict(status="accepted", added=added, replayed=replayed, total=total,
                currency="NOK", added_minor=added_minor)
