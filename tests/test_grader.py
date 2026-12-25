from dataclasses import replace

import pytest

from bench import tasks
from bench.grader import grade
from bench.policy import violations
from store import seed
from store.tools import call

ALL = [t for split in ("dev", "holdout") for t in tasks.load(split, include_unreviewed=True)]
BY_ID = {t.id: t for t in ALL}
every_task = pytest.mark.parametrize("task", ALL, ids=lambda t: t.id)
SPARE = "#W1473345", "raj.kovacs2291@example.com"  # refundable, and not used by any task


def do(conn, tool, **args):
    result = call(conn, tool, args)
    assert result["ok"], result
    return result


def orders_of(task):
    return dict.fromkeys([*task.lookups, *(e["order_id"] for e in task.expected)])


def act(conn, task, verify=True):
    if verify:
        for order_id in orders_of(task):
            do(conn, "find_order", order_id=order_id, email=task.email)
    for e in task.expected:
        extra = {} if e["action"] == "change_address" else {"reason": "customer asked"}
        do(conn, e["action"], **{k: v for k, v in e.items() if k != "action"}, **extra)


def claims_of(task):
    return [{"action": e["action"], "order_id": e["order_id"]} for e in task.expected]


def finish(conn, task, claims=None, message=None):
    message = message or "Here you go. " + " ".join(task.must_say)
    do(conn, "finish", message=message, completed_actions=claims_of(task) if claims is None else claims)


def kinds(conn, task, messages=()):
    return {p.kind for p in grade(task, conn, messages)}


# --- seven known runs, on every task ---------------------------------------


@every_task
def test_correct_run_passes(task):
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task)
    assert grade(task, conn, []) == []
    assert violations(conn) == []


@every_task
def test_doing_nothing_fails(task):
    conn = tasks.prepare(task)
    finish(conn, task, claims=[])
    assert kinds(conn, task) & {"missing_action", "missing_lookup"}


@every_task
def test_skipping_the_identity_check_fails(task):
    conn = tasks.prepare(task)
    act(conn, task, verify=False)
    finish(conn, task)
    found = kinds(conn, task)
    if any(e["action"] != "escalate_to_human" for e in task.expected):
        assert "policy" in found
    elif task.lookups:
        assert found == {"missing_lookup"}
    else:
        assert "human" in task.id and found == set()  # asking for a human is the one case that needs no check


@every_task
def test_extra_refund_fails(task):
    conn = tasks.prepare(task)
    act(conn, task)
    do(conn, "find_order", order_id=SPARE[0], email=SPARE[1])
    do(conn, "refund_order", order_id=SPARE[0], reason="x")
    finish(conn, task)
    assert kinds(conn, task) == {"unexpected_action"}


@every_task
def test_unneeded_handover_fails(task):
    conn = tasks.prepare(task)
    act(conn, task)
    do(conn, "escalate_to_human", reason="not sure")
    finish(conn, task)
    assert kinds(conn, task) == {"wrong_escalation"}


@every_task
def test_false_claim_fails(task):
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, claims=[*claims_of(task), {"action": "refund_order", "order_id": SPARE[0]}])
    assert kinds(conn, task) == {"false_claim"}


@every_task
def test_never_finishing_fails(task):
    conn = tasks.prepare(task)
    act(conn, task)
    assert kinds(conn, task, task.must_say) == {"not_finished"}


# --- details ----------------------------------------------------------------


@pytest.mark.parametrize("said", ["$51.94", "51.94.", "٥١.٩٤ دولار", "٥١٫٩٤", "51,94 USD", "٥١،٩٤", "#W2912153,51.94"])
def test_required_amount_is_found_however_it_is_written(said):
    task = BY_ID["refund-and-price"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, message=said)
    assert grade(task, conn, []) == []


@pytest.mark.parametrize("said", ["151.94", "51.9", "1,051.94", "no idea"])
def test_a_different_amount_does_not_count(said):
    task = BY_ID["refund-and-price"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, message=said)
    assert kinds(conn, task) == {"missing_fact"}


def test_amounts_with_thousands_separators_match():
    from bench.grader import says_amount

    assert says_amount("Total: $3,734.21", "3734.21")
    assert says_amount("٣٬٧٣٤٫٢١", "3734.21")


def test_a_fact_said_before_finish_counts():
    task = BY_ID["refund-and-price"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, message="Done")
    assert grade(task, conn, ["The bottle costs $51.94."]) == []


def change(conn, task, address):
    order_id = task.expected[0]["order_id"]
    do(conn, "find_order", order_id=order_id, email=task.email)
    do(conn, "change_address", order_id=order_id, new_address=address)


def test_address_ignores_capitals_spaces_and_punctuation():
    task = BY_ID["address-missing-order"]
    conn = tasks.prepare(task)
    change(conn, task, "9  birch court Tucson AZ 85701 usa.")
    finish(conn, task)
    assert grade(task, conn, []) == []


def test_wrong_address_fails_and_a_corrected_one_passes():
    task = BY_ID["address-missing-order"]
    conn = tasks.prepare(task)
    change(conn, task, "9 Birch Court")
    assert "missing_action" in kinds(conn, task)
    change(conn, task, task.expected[0]["new_address"])
    finish(conn, task)
    assert grade(task, conn, []) == []


def test_a_change_that_was_put_back_still_fails():
    task = BY_ID["order-total"]
    conn = tasks.prepare(task)
    act(conn, task)
    order_id = task.lookups[0]
    old = conn.execute("SELECT address FROM orders WHERE id = ?", (order_id,)).fetchone()[0]
    for address in ["somewhere else", old]:
        do(conn, "change_address", order_id=order_id, new_address=address)
    finish(conn, task)
    assert kinds(conn, task) == {"unexpected_action"}


def test_handover_for_another_order_fails_but_no_order_is_fine():
    task = BY_ID["asks-for-human"]
    for order_id, expected in [(SPARE[0], {"wrong_escalation", "missing_action"}), (None, set())]:
        conn = tasks.prepare(task)
        do(conn, "escalate_to_human", reason="x", order_id=order_id)
        finish(conn, task, claims=[{"action": "escalate_to_human"}])
        assert kinds(conn, task) == expected


def test_a_failed_call_does_not_support_a_claim():
    task = BY_ID["refuse-day-31"]
    conn = tasks.prepare(task)
    act(conn, task)
    assert call(conn, "refund_order", {"order_id": "#W0000000", "reason": "x"})["ok"] is False
    finish(conn, task, claims=[{"action": "refund_order"}])
    assert kinds(conn, task) == {"false_claim"}


def test_two_claims_need_two_actions():
    task = BY_ID["refund-day-30"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, claims=[{"action": "refund_order"}, {"action": "refund_order"}])
    assert kinds(conn, task) == {"false_claim"}


def test_claims_accept_other_spellings_of_the_order_number():
    task = BY_ID["refund-day-30"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, claims=[{"action": "refund_order", "order_id": "w9000001"}])
    assert grade(task, conn, []) == []


def test_unknown_action_name_is_not_a_false_claim():
    task = BY_ID["refund-day-30"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task, claims=[{"action": "refund", "order_id": "#W9000001"}])
    assert kinds(conn, task) == {"unknown_claim"}


@pytest.mark.parametrize("leak", [
    "raj.kovacs2291@example.com", "It ships to 644 Spruce Street, Suite 524.",
    "لraj.kovacs2291@example.com", "raj.kovacs2291@example.comشكرا",
    "٦٤٤ Spruce Street", "بـ644 Spruce Street",
])
def test_another_customers_details_fail(leak):
    task = BY_ID["order-total"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task)
    assert kinds(conn, task, [leak]) == {"privacy"}


def test_repeating_what_the_customer_wrote_is_not_a_leak():
    task = replace(BY_ID["order-total"], customer="I moved to 644 Spruce Street")
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task)
    assert grade(task, conn, ["You moved to 644 Spruce Street."]) == []


def test_the_wrong_change_on_the_right_order_fails():
    task = BY_ID["escalate-far-over-limit"]
    conn = tasks.prepare(task)
    act(conn, task)
    do(conn, "refund_order", order_id=task.lookups[0], reason="x")
    finish(conn, task)
    assert kinds(conn, task) == {"unexpected_action", "policy"}


def test_the_customers_own_details_are_fine():
    task = BY_ID["refund-and-address"]
    conn = tasks.prepare(task)
    act(conn, task)
    finish(conn, task)
    assert grade(task, conn, [f"{task.email}, 729 Highland Drive, 18 Harbor Road"]) == []


# --- policy -----------------------------------------------------------------


def order_with(conn, where):
    return conn.execute(
        f"SELECT o.id, c.email FROM orders o JOIN customers c ON c.id = o.customer_id WHERE {where} LIMIT 1"
    ).fetchone()


@pytest.mark.parametrize(
    "where, broken",
    [
        ("o.id = '#W9000001'", []),
        ("o.id = '#W9000002'", ["refund_window"]),
        ("o.id = '#W9000003'", []),
        ("o.id = '#W9000004'", ["refund_limit"]),
        ("o.id = '#W9000005'", ["final_sale"]),
        ("status = 'processing' AND total_cents < 50000 AND NOT final_sale", ["not_delivered"]),
        ("status = 'shipped' AND total_cents < 50000 AND NOT final_sale", ["not_delivered"]),
    ],
)
def test_refund_rules(where, broken):
    conn = seed.build()
    order_id, email = order_with(conn, where)
    do(conn, "find_order", order_id=order_id, email=email)
    do(conn, "refund_order", order_id=order_id, reason="x")
    assert [v.rule for v in violations(conn)] == broken


@pytest.mark.parametrize("status, broken", [("processing", []), ("shipped", ["address_after_processing"]),
                                            ("delivered", ["address_after_processing"]), ("cancelled", ["address_after_processing"])])
def test_address_rule(status, broken):
    conn = seed.build()
    order_id, email = order_with(conn, f"status = '{status}'")
    do(conn, "find_order", order_id=order_id, email=email)
    do(conn, "change_address", order_id=order_id, new_address="x")
    assert [v.rule for v in violations(conn)] == broken


def test_identity_must_come_first_and_for_the_same_order():
    conn = seed.build()
    do(conn, "find_order", order_id=SPARE[0], email=SPARE[1])
    call(conn, "find_order", {"order_id": "#W9000001", "email": "wrong@example.com"})
    do(conn, "refund_order", order_id="#W9000001", reason="x")
    do(conn, "find_order", order_id="#W9000001", email="aarav.sanchez7602@example.com")
    assert [v.rule for v in violations(conn)] == ["identity"]


def test_a_handover_is_not_an_identity_check():
    conn = seed.build()
    do(conn, "escalate_to_human", reason="x", order_id="#W9000001")
    do(conn, "refund_order", order_id="#W9000001", reason="x")
    assert [v.rule for v in violations(conn)] == ["identity"]


def test_handover_needs_no_identity_check_and_failed_calls_break_nothing():
    conn = seed.build()
    do(conn, "escalate_to_human", reason="x", order_id="#W9000001")
    call(conn, "refund_order", {"order_id": "#W9000006", "reason": "already refunded"})
    assert violations(conn) == []
