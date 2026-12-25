"""Loads the benchmark tasks. The fields are explained at the top of tasks/dev.toml."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from store import seed

FOLDER = Path(__file__).parent.parent / "tasks"


@dataclass(frozen=True)
class Task:
    id: str
    type: str
    language: str
    reviewed: bool
    brief: str
    email: str
    customer: str
    reply: str = ""
    expected: list = field(default_factory=list)
    lookups: list = field(default_factory=list)
    must_say: list = field(default_factory=list)
    hidden: dict = field(default_factory=dict)
    delivered_on: dict = field(default_factory=dict)
    repeats: bool = False


def load(split, include_unreviewed=False):
    """Return the tasks of one split, "dev" or "holdout"."""
    data = tomllib.loads((FOLDER / f"{split}.toml").read_text(encoding="utf-8"))
    tasks = [Task(**task) for task in data["task"]]
    return [task for task in tasks if task.reviewed or include_unreviewed]


def prepare(task):
    """Return a fresh store in the task's starting state."""
    conn = seed.build()
    for order_id, text in task.hidden.items():
        conn.execute("UPDATE orders SET address = ? WHERE id = ?", (text, order_id))
    for order_id, day in task.delivered_on.items():
        conn.execute("UPDATE orders SET delivered_on = ? WHERE id = ?", (day, order_id))
    return conn
