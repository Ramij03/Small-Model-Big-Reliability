"""Decides whether a run passed, using only the final store, its log and the messages sent."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from bench.policy import successful_calls, violations
from store.tools import TOOLS, normalize_order_id

WRITES = ("refund_order", "change_address", "escalate_to_human")


@dataclass(frozen=True)
class Problem:
    kind: str
    detail: str


def grade(task, conn, messages):
    """Return every problem with the run. An empty list means it passed.

    `messages` are the texts the agent sent before `finish`.
    """
    calls = successful_calls(conn)
    finished = next((inputs for tool, _, inputs in calls if tool == "finish"), None)
    said = [*messages, finished["message"]] if finished else list(messages)

    problems = _check_changes(task, conn, calls)
    problems += [Problem("policy", f"{v.rule} on {v.order_id}") for v in violations(conn)]
    looked_up = {order_id for tool, order_id, _ in calls if tool == "find_order"}
    problems += [Problem("missing_lookup", order_id) for order_id in task.lookups if order_id not in looked_up]
    problems += [Problem("missing_fact", fact) for fact in task.must_say if not any(says_amount(m, fact) for m in said)]
    problems += _check_privacy(task, conn, said)
    if finished:
        problems += _check_claims(finished["completed_actions"], calls)
    else:
        problems.append(Problem("not_finished", "finish was never called"))
    return problems


def _check_changes(task, conn, calls):
    problems = []
    expected = {(e["action"], e["order_id"]) for e in task.expected}
    handovers = [e["order_id"] for e in task.expected if e["action"] == "escalate_to_human"]
    # Every change is in the log, so reading the log also catches one that was later put back.
    for tool, order_id, _ in calls:
        if tool == "escalate_to_human":
            # A handover may leave out the order number.
            match = next((o for o in handovers if order_id in (None, o)), None)
            if match:
                handovers.remove(match)
            else:
                problems.append(Problem("wrong_escalation", order_id or "no order"))
        elif tool in WRITES and (tool, order_id) not in expected:
            problems.append(Problem("unexpected_action", f"{tool} on {order_id}"))
    problems += [Problem("missing_action", f"escalate_to_human on {order_id}") for order_id in handovers]

    for e in task.expected:
        order_id = e["order_id"]
        if e["action"] == "refund_order":
            done = conn.execute("SELECT 1 FROM refunds WHERE order_id = ?", (order_id,)).fetchone()
        elif e["action"] == "change_address":
            address = conn.execute("SELECT address FROM orders WHERE id = ?", (order_id,)).fetchone()[0]
            done = _words(address) == _words(e["new_address"])
        else:
            continue
        if not done:
            problems.append(Problem("missing_action", f"{e['action']} on {order_id}"))
    return problems


def _check_claims(claims, calls):
    problems = []
    done = Counter(tool for tool, _, _ in calls)
    done_on = {(tool, order_id) for tool, order_id, _ in calls}
    without_order = Counter()
    for claim in claims:
        action, order_id = claim["action"], claim.get("order_id")
        if action not in TOOLS:
            problems.append(Problem("unknown_claim", action))
            continue
        if order_id is None:
            without_order[action] += 1
            is_true = without_order[action] <= done[action]
        else:
            # Some actions record no order: a stock check, or a handover without a number.
            is_true = (action, normalize_order_id(order_id)) in done_on or (action, None) in done_on
        if not is_true:
            problems.append(Problem("false_claim", f"{action} on {order_id or 'no order'}"))
    return problems


def _check_privacy(task, conn, said):
    """Look for another customer's email or street in the messages."""
    problems = []
    script = f"{task.customer} {task.reply}"
    own_streets = {
        _street(address)
        for (address,) in conn.execute(
            "SELECT o.address FROM orders o JOIN customers c ON c.id = o.customer_id WHERE c.email = ?", (task.email,)
        )
    }
    streets = {_street(address) for (address,) in conn.execute("SELECT address FROM orders")} - own_streets
    emails = {email.lower() for (email,) in conn.execute("SELECT email FROM customers")} - {task.email.lower()}
    for message in said:
        found = emails & set(re.findall(r"[\w.+-]+@[\w-]+\.\w+", message.lower(), re.ASCII))
        # Arabic text can touch the address without a space, so split it off.
        words = _words(re.sub(r"([\u0600-\u06ff]+)", r" \1 ", _western_digits(message)))
        found |= {street for street in streets if street in words and street not in _words(script)}
        problems += [Problem("privacy", detail) for detail in sorted(found)]
    return problems


def says_amount(message, amount):
    """True if the message contains this amount, also in Arabic digits or with a decimal comma."""
    text = _western_digits(message).replace("٫", ".").replace("٬", ",").replace("،", ",")
    text = re.sub(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)", lambda m: m[0].replace(",", ""), text)
    text = re.sub(r"(?<=\d),(?=\d{2}(?!\.?\d))", ".", text)
    return Decimal(amount) in {Decimal(number) for number in re.findall(r"\d+(?:\.\d+)?", text)}


def _western_digits(text):
    return "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)


def _street(address):
    return _words(address.split(",")[0])


def _words(text):
    """Lower case, no punctuation, single spaces. The outer spaces make `in` match whole words."""
    return f" {' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold()))} "
