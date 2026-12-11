"""A single-day rehearsal calendar with an explicit offer and commit boundary."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
from threading import Lock
from time import time
from typing import Callable, Protocol
from uuid import uuid4


@dataclass(frozen=True)
class Room:
    name: str
    capacity: int
    step_free: bool
    nok: int


ROOMS = (
    Room("Juniper", 4, False, 220),
    Room("Birch", 8, True, 330),
    Room("Cedar", 12, True, 540),
)
SLOTS = ("10:00", "13:00", "16:00")
QUOTE_SECONDS = 120  # Validity only. The studio does not hold the room.


class Interpreter(Protocol):
    """An optional future language model gets no calendar or write capability."""
    def extract(self, text: str) -> dict | None: ...


def decision(status: str, reason: str, **fields) -> dict:
    return {"status": status, "reason": reason, **fields}


def valid_ids(*keys: str) -> bool:
    return all(isinstance(key, str) and key.strip() and len(key) <= 100 for key in keys)


def initialise(db: sqlite3.Connection) -> None:
    """Called inside the same writer lock as all other first-run initialisation."""
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 1:
        if db.execute("PRAGMA application_id").fetchone()[0] != 0x54494D42:
            raise ValueError("Choose a Timbre calendar file.")
        return
    if version or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
        raise ValueError("Choose an empty file or a supported Timbre calendar.")
    db.execute("""
        CREATE TABLE quotes (
            id TEXT PRIMARY KEY NOT NULL, room TEXT NOT NULL, slot TEXT NOT NULL,
            offer TEXT NOT NULL, expires REAL NOT NULL,
            UNIQUE (id, room, slot)
        )""")
    db.execute("""
        CREATE TABLE calendar (
            room TEXT NOT NULL, slot TEXT NOT NULL,
            quote_id TEXT UNIQUE, booking_id TEXT UNIQUE,
            PRIMARY KEY (room, slot),
            CHECK ((quote_id IS NULL) = (booking_id IS NULL)),
            FOREIGN KEY (quote_id, room, slot) REFERENCES quotes (id, room, slot)
        )""")
    db.execute("""
        CREATE TABLE receipts (
            command_id TEXT PRIMARY KEY NOT NULL,
            quote_id TEXT NOT NULL REFERENCES quotes (id), result TEXT NOT NULL
        )""")
    # Unavailable fixtures have no associated visitor quote or booking ID.
    initial = [(r.name, "16:00") for r in ROOMS] + [("Birch", "13:00")]
    db.executemany("INSERT INTO calendar (room, slot) VALUES (?, ?)", initial)
    db.execute("PRAGMA application_id = 0x54494D42")  # TIMB
    db.execute("PRAGMA user_version = 1")


class Desk:
    """Each worker opens its own Desk, pointing to the same local file."""

    def __init__(self, clock: Callable[[], float] = time, *, database: str | Path = ":memory:"):
        self.clock = clock  # Absolute timestamps survive a process restart.
        self._lock = Lock()
        self._db = sqlite3.connect(
            database, isolation_level=None, check_same_thread=False, timeout=5
        )
        try:
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.execute("PRAGMA synchronous = FULL")
            with self._transaction() as db:
                initialise(db)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextmanager
    def _transaction(self):
        # The lock only protects one connection across HTTP threads. SQLite
        # serialises writers across *all* connections before any decision reads.
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            yield self._db  # Connection context commits on success, rolls back on error.

    @property
    def bookings(self) -> dict[str, str]:
        """Read-only snapshot for inspection and the scenario runner."""
        with self._lock:
            return dict(self._db.execute(
                "SELECT quote_id, booking_id FROM calendar WHERE quote_id IS NOT NULL"
            ))

    def from_text(self, text: str, interpreter: Interpreter) -> dict:
        try:
            fields = interpreter.extract(text)
        except (ValueError, TimeoutError, ConnectionError):
            return decision("handoff", "Interpreter unavailable. Ask the studio team.")
        return self.quote(fields)

    def quote(self, fields: object) -> dict:
        if not isinstance(fields, dict) or set(fields) != {"slot", "guests", "step_free"}:
            return decision("clarify", "Confirm time, group size and step-free access.")
        slot, n, access = fields["slot"], fields["guests"], fields["step_free"]
        if slot not in SLOTS or type(n) is not int or n < 1 or type(access) is not bool:
            return decision("clarify", "Choose a listed time, a positive group size and an access preference.")
        suitable = [r for r in ROOMS if n <= r.capacity and (not access or r.step_free)]
        if not suitable:
            return decision("handoff", "No room fits this group. Ask about an alternative space.")
        with self._transaction() as db:
            busy = {row[0] for row in db.execute("SELECT room FROM calendar WHERE slot=?", (slot,))}
            free = [r for r in suitable if r.name not in busy]
            if not free:
                return decision("handoff", "All suitable rooms are booked. Ask about another time.")
            room = min(free, key=lambda r: r.nok)
            qid = uuid4().hex
            offer = {"room": asdict(room), "slot": slot, "guests": n, "step_free": access}
            db.execute(
                "INSERT INTO quotes (id, room, slot, offer, expires) VALUES (?, ?, ?, ?, ?)",
                (qid, room.name, slot, json.dumps(offer), self.clock() + QUOTE_SECONDS),
            )
            return decision("quoted", "Lowest price among rooms that fit and are free.",
                            quote_id=qid, valid_seconds=QUOTE_SECONDS, **offer,
                            suitable=[r.name for r in suitable], available=[r.name for r in free])

    def compete(self, quote_id: str) -> dict:
        """Demo fixture only. Another party takes the proposed room."""
        with self._transaction() as db:
            changed = db.execute("""
                INSERT INTO calendar (room, slot)
                SELECT room, slot FROM quotes WHERE id=? AND expires>?
                ON CONFLICT (room, slot) DO NOTHING""", (quote_id, self.clock()))
            if not changed.rowcount:
                return decision("rejected", "Choose an open quote.")
            return decision("simulated", "Another group just took the room. Try confirming.")

    @staticmethod
    def _previous(db: sqlite3.Connection, quote_id: str, command_id: str) -> dict | None:
        old = db.execute(
            "SELECT quote_id, result FROM receipts WHERE command_id=?", (command_id,)
        ).fetchone()
        if old is None:
            return None
        if old["quote_id"] != quote_id:
            return decision("rejected", "This command ID belongs to another quote.")
        return {**json.loads(old["result"]), "replay": True}

    def receipt(self, quote_id: str, command_id: str) -> dict:
        """Read-only lookup after an interrupted HTTP response. Never confirms."""
        if not valid_ids(quote_id, command_id):
            return decision("rejected", "Missing or invalid quote or command ID.")
        with self._lock:
            old = self._previous(self._db, quote_id, command_id)
            if old is not None:
                return old
            row = self._db.execute("SELECT offer FROM quotes WHERE id=?", (quote_id,)).fetchone()
            if row is None:
                return decision("rejected", "Unknown quote. Check which calendar is running.")
            # Another connection may still commit. Never report a failed booking
            # merely because we haven't observed a receipt.
            return decision("pending", "No receipt observed. Retry the same confirmation.",
                            **json.loads(row["offer"]))

    def confirm(self, quote_id: str, command_id: str, approved: bool) -> dict:
        if approved is not True:
            return decision("rejected", "Explicit confirmation is required.")
        if not valid_ids(quote_id, command_id):
            return decision("rejected", "Missing or invalid quote or command ID.")
        with self._transaction() as db:
            old = self._previous(db, quote_id, command_id)
            if old is not None:
                return old
            row = db.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone()
            if row is None:
                return decision("rejected", "Unknown quote.")
            offer = json.loads(row["offer"])
            existing = db.execute(
                "SELECT booking_id FROM calendar WHERE quote_id=?", (quote_id,)
            ).fetchone()
            if existing:
                result = decision("booked", "Already reserved.", booking_id=existing[0], **offer)
            elif self.clock() >= row["expires"]:
                result = decision("expired", "Quote expired. Check availability again.")
            else:
                bid = uuid4().hex
                inserted = db.execute("""
                    INSERT INTO calendar (room, slot, quote_id, booking_id)
                    VALUES (?, ?, ?, ?) ON CONFLICT (room, slot) DO NOTHING""",
                    (row["room"], row["slot"], quote_id, bid))
                if inserted.rowcount:
                    result = decision("booked", "Reservation recorded.", booking_id=bid, **offer)
                else:
                    result = decision("conflict", "Room no longer available. Request a new quote.")
            db.execute("INSERT INTO receipts (command_id, quote_id, result) VALUES (?, ?, ?)",
                       (command_id, quote_id, json.dumps(result)))
            return {**result, "replay": False}
