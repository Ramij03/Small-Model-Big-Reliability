"""Refunds that wait for a person. They are saved in a file, so a restart forgets none and no order is paid back twice."""

import sqlite3
from pathlib import Path

PATH = Path(__file__).parent.parent / "out" / "live" / "refunds.db"
WAITING = "waiting", "a person at the shop approves every refund, whatever the reason, and will write in this chat, not by email. Nothing more is known yet"
ANSWERS = {
    "waiting": WAITING,
    "approved": WAITING,  # a person said yes, but the shop has not confirmed it yet
    "denied": ("no", "a person at the shop has already decided against this refund"),
    "done": ("human", "this refund was made before, but the shop does not show it"),
}


class Refunds:
    def __init__(self, path=PATH):
        if path != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS refunds (order_id TEXT PRIMARY KEY, chat INTEGER NOT NULL, cents INTEGER NOT NULL,
               reason TEXT NOT NULL, words TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('waiting', 'approved', 'denied', 'done')))"""
        )

    def ask(self, chat, order_id, cents, reason, words):
        """Ask for a refund, once per order. Returns the answer for now and why. `words` is what the customer wrote."""
        self.conn.execute(
            """INSERT INTO refunds (order_id, chat, cents, reason, words, state) VALUES (?, ?, ?, ?, ?, 'waiting') ON CONFLICT DO UPDATE
               SET chat = excluded.chat, cents = excluded.cents, reason = excluded.reason, words = excluded.words WHERE state IN ('waiting', 'approved')""",
            (order_id, chat, cents, reason, words),
        )
        return ANSWERS[self.conn.execute("SELECT state FROM refunds WHERE order_id = ?", (order_id,)).fetchone()[0]]

    def waiting(self, chat, order_id):
        """(state, cents, reason, words) of a refund that this chat may still decide about, or None."""
        return self.conn.execute(
            "SELECT state, cents, reason, words FROM refunds WHERE chat = ? AND order_id = ? AND state IN ('waiting', 'approved')", (chat, order_id)
        ).fetchone()

    def set(self, order_id, state):
        self.conn.execute("UPDATE refunds SET state = ? WHERE order_id = ?", (state, order_id))
