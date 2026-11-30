"""Persistent conservative reservations, with a single owner per ledger."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
import os
from pathlib import Path
import sqlite3


MICRO = Decimal(1_000_000)


def micros(value):
    return int((value * MICRO).to_integral_value(rounding=ROUND_CEILING))


def dollars(value):
    return float(Decimal(value) / MICRO)


def cost(pricing, input_tokens, cached_input_tokens, output_tokens):
    # Prices are USD per million tokens, so this sum is already micro-USD.
    amount = ((input_tokens - cached_input_tokens) * pricing.input
              + cached_input_tokens * pricing.cached_input
              + output_tokens * pricing.output)
    return int(amount.to_integral_value(rounding=ROUND_CEILING))


class BudgetError(Exception):
    def __init__(self, code):
        self.code = code


class Ledger:
    def __init__(self, config, now=None):
        self.config = config
        self.now = now or (lambda: datetime.now(timezone.utc))
        path = Path(config.ledger_path)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # SQLite's exclusive locking mode retains the lock across transactions.
        # A second gateway using this ledger must fail rather than resetting a
        # live request to unknown or multiplying its allowed concurrency.
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        self.db = sqlite3.connect(path, timeout=0, isolation_level=None,
                                  check_same_thread=False)
        try:
            self.db.execute("PRAGMA locking_mode=EXCLUSIVE")
            self.db.execute("BEGIN EXCLUSIVE")
            self.db.execute("""CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, model TEXT NOT NULL,
                status TEXT NOT NULL, reserved INTEGER NOT NULL,
                spent INTEGER NOT NULL DEFAULT 0,
                input_tokens INTEGER, cached_input_tokens INTEGER, output_tokens INTEGER
            )""")
            self.db.execute("UPDATE requests SET status='unknown' WHERE status='pending'")
            self.db.execute("COMMIT")
        except Exception:
            self.db.close()
            raise

    def _totals(self):
        now = self.now().astimezone(timezone.utc)
        day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        # Unknown reservations carry across calendar boundaries until reconciled.
        # They are never silently released after a timeout or restart.
        row = self.db.execute("""SELECT
            COALESCE(SUM(CASE WHEN substr(created,1,10)=? THEN spent ELSE 0 END),0),
            COALESCE(SUM(CASE WHEN substr(created,1,7)=? THEN spent ELSE 0 END),0),
            COALESCE(SUM(CASE WHEN status IN ('pending','unknown') THEN reserved ELSE 0 END),0)
            FROM requests""", (day, month)).fetchone()
        return row

    def usage(self):
        day, month, reserved = self._totals()
        return {"daily_usd": dollars(day), "monthly_usd": dollars(month),
                "reserved_usd": dollars(reserved)}

    def reserve(self, request_id, input_tokens):
        amount = cost(self.config.pricing, input_tokens, 0, self.config.max_output_tokens)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM requests WHERE id=?", (request_id,)).fetchone():
                raise BudgetError("duplicate_request")
            if self.db.execute("SELECT 1 FROM requests WHERE status='pending'").fetchone():
                raise BudgetError("busy")
            day, month, reserved = self._totals()
            if (day + reserved + amount > micros(self.config.daily_budget_usd)
                    or month + reserved + amount > micros(self.config.monthly_budget_usd)):
                raise BudgetError("budget_exceeded")
            self.db.execute("INSERT INTO requests(id,created,model,status,reserved) VALUES(?,?,?,'pending',?)",
                            (request_id, self.now().astimezone(timezone.utc).isoformat(),
                             self.config.model, amount))
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def settle(self, request_id, usage):
        amount = cost(self.config.pricing, **usage)
        self.db.execute("""UPDATE requests SET status='complete', spent=?,
            input_tokens=?, cached_input_tokens=?, output_tokens=? WHERE id=? AND status='pending'""",
                        (amount, usage["input_tokens"], usage["cached_input_tokens"],
                         usage["output_tokens"], request_id))
        return dollars(amount)

    def unknown(self, request_id):
        self.db.execute("UPDATE requests SET status='unknown' WHERE id=? AND status='pending'",
                        (request_id,))

    def reject(self, request_id):
        """Release only a reservation known not to have reached generation."""
        self.db.execute("UPDATE requests SET status='rejected' WHERE id=? AND status='pending'",
                        (request_id,))

    def close(self):
        self.db.close()
