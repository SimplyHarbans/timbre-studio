"""Durable local consent and private read-only links for one demo shift."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_urlsafe
import sqlite3

import pilot

APP_ID = 0x54425243
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def digest(token):
    return sha256(token.encode("ascii")).hexdigest()


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


class Recovery:
    def __init__(self, directory):
        directory = Path(directory)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = directory / "recovery.sqlite3"
        self.calendar = directory / "calendar.sqlite3"
        self.register = directory / "register.sqlite3"
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            if app_id == 0 and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                db.execute("CREATE TABLE shift (id INTEGER PRIMARY KEY CHECK (id=1))")
                db.execute("""
                    CREATE TABLE offers (
                        id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE,
                        quote_id TEXT NOT NULL UNIQUE, command_id TEXT NOT NULL UNIQUE,
                        terms TEXT NOT NULL, consent INTEGER CHECK (consent IN (0, 1))
                    )""")
                db.execute(f"PRAGMA application_id = {APP_ID}")
            if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
                raise ValueError("Choose a Timbre recovery directory.")

    def connect(self):
        db = sqlite3.connect(self.db, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def started(self):
        with closing(read_only(self.db)) as db:
            return db.execute("SELECT 1 FROM shift").fetchone() is not None

    def start(self):
        with closing(self.connect()) as db, db:
            return bool(db.execute("INSERT OR IGNORE INTO shift VALUES (1)").rowcount)

    def issue(self, quote_id, terms):
        token = token_urlsafe(32)
        keys = pilot.confirmation_keys(quote_id, terms)
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO offers (digest, quote_id, command_id, terms) VALUES (?, ?, ?, ?)",
                       (digest(token), quote_id, keys["command_id"], json.dumps(terms)))
        return token

    def decide(self, quote_id, approved):
        if type(approved) is not bool:
            return False
        with closing(self.connect()) as db, db:
            return bool(db.execute("UPDATE offers SET consent=? WHERE quote_id=? AND consent IS NULL",
                                   (approved, quote_id)).rowcount)

    def find(self, token=None):
        with closing(read_only(self.db)) as db:
            db.row_factory = sqlite3.Row
            if token is None:
                return db.execute("SELECT * FROM offers ORDER BY id DESC LIMIT 1").fetchone()
            return db.execute("SELECT * FROM offers WHERE digest=?", (digest(token),)).fetchone()

    def outcome(self, row):
        if row is None:
            return {"status": "unknown"}
        if row["consent"] is None:
            return {"status": "unapproved"}
        if row["consent"] == 0:
            return {"status": "declined"}
        # The calendar inserts this exact command receipt with the booking.
        # Open both stores read-only, even while the coordinator is available.
        if not self.calendar.is_file():
            return {"status": "pending"}
        with closing(read_only(self.calendar)) as db:
            stored = db.execute("SELECT result FROM receipts WHERE quote_id=? AND command_id=?",
                                (row["quote_id"], row["command_id"])).fetchone()
        if stored is None:
            return {"status": "pending"}
        result = json.loads(stored[0])
        if result["status"] != "booked":
            return {"status": result["status"]}
        booking = pilot.booking_from_receipt(result, json.loads(row["terms"]))
        # A link never returns a command ID, another offer, or customer data.
        return {"status": "booked", **{key: booking[key] for key in
                ("booking_id", "room", "slot", "amount_minor", "currency")}}

    def lookup(self, token):
        if not TOKEN.fullmatch(token):
            return {"status": "unknown"}
        return self.outcome(self.find(token))

    def current_invoice_report(self):
        row = self.find()
        return self.invoice_report(row, self.outcome(row))

    def invoice_report(self, row, receipt):
        if receipt["status"] != "booked":
            return None
        terms = json.loads(row["terms"])
        booking = {**receipt, **{k: terms[k] for k in ("request_id", "customer_id")}}
        del booking["status"]
        invoice = pilot.invoice_for(booking)
        offer = dict(terms, quote_id=row["quote_id"])
        approval = dict(offer, command_id=row["command_id"], source="operator")
        # The register uses the same approval and invoice claim as the full
        # pilot report. This projection adds no unobserved recovery events.
        return dict(schema="timbre.pilot.v1", bookings=[booking], invoices=[invoice], events=[
            dict(offer, type="quoted"), dict(approval, type="approved"),
            dict(booking, type="booked"),
            dict(invoice, type="invoice_exported", request_id=terms["request_id"]),
        ])
