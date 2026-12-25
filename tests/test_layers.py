"""Each reliability layer on its own, with no model. Layer 0 must behave exactly as it was measured."""

import hashlib
import json
from pathlib import Path

import pytest

from bench import agent, policy
from bench.client import ModelError
from bench.layers import AVAILABLE, Layers
from store import seed
from store.tools import TOOLS
from test_agent import FIND, FINISH, MISSING, REFUND, Recorded, reply, tool

BASELINE = Path(__file__).parent.parent / "results/baseline"
TODAY = "2026-06-15"


def layers(*active, heard=""):
    helper = Layers(active, seed.build(), TODAY, agent.TOOL_DESCRIPTIONS)
    helper.hear(heard)
    return helper


def owner(conn, order_id):
    return conn.execute(
        "SELECT c.email FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ?", (order_id,)
    ).fetchone()[0]


def knowing(*active, order_id):
    """Layers for a customer who gave the right number and email, after the order was looked up."""
    email = owner(seed.build(), order_id)
    helper = layers(*active, heard=f"My order is {order_id} and my email is {email}")
    assert helper.call("find_order", {"order_id": order_id, "email": email})["ok"]
    return helper


# --- layer 0 ----------------------------------------------------------------


@pytest.mark.parametrize("path", sorted(BASELINE.glob("*-0.json")), ids=lambda p: p.stem)
def test_layer_0_still_does_what_was_measured(path):
    saved = json.loads(path.read_text(encoding="utf-8"))
    task = next(t for t in agent.tasks.load("dev") if t.id == saved["task"])
    again = agent.run(task, Recorded(*saved["replies"]), saved["seed"], layers=[])
    for key in ("messages", "problems", "actions", "status", "passed", "model_calls", "prompt_tokens"):
        assert again[key] == saved[key]


def test_layer_0_tool_descriptions_are_the_measured_ones():
    text = json.dumps(layers().tools, ensure_ascii=False, sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == "f16cf6b45ba6acaf78431b50126709495cc6ca4aed30156bf7218c437250ac23"


def test_unknown_layers_are_refused():
    assert AVAILABLE == (1, 3, 4, 5, 6, 7)
    with pytest.raises(ValueError, match="2"):
        layers(1, 2)


# --- layer 1: better tools --------------------------------------------------


def test_layer_1_explains_the_tools_and_the_errors():
    helper = layers(1)
    described = {t["function"]["name"]: t["function"] for t in helper.tools}
    assert set(described) == set(TOOLS)
    assert "own words" in described["refund_order"]["parameters"]["properties"]["reason"]["description"]
    assert "policy says no" in described["escalate_to_human"]["description"]
    error = helper.call("check_stock", {"product": "كرسي"})["error"]
    assert error.startswith("No product matches that name") and "English" in error
    assert "English" not in layers().call("check_stock", {"product": "كرسي"})["error"]


def test_layers_do_not_change_the_shared_descriptions():
    before = json.dumps(agent.TOOL_DESCRIPTIONS)
    layers(*AVAILABLE)
    assert json.dumps(agent.TOOL_DESCRIPTIONS) == before


# --- layer 3: checks before acting ------------------------------------------


def test_layer_3_blocks_an_email_the_customer_never_wrote():
    helper = layers(3, heard="order #w9000003, email Anya.Jackson9742@example.com")
    blocked = helper.call("find_order", {"order_id": "W9000003", "email": "tanya.jackson9742@example.com"})
    assert not blocked["ok"] and "tanya.jackson9742@example.com" in blocked["error"]
    assert not helper.call("find_order", {"order_id": "W9000004", "email": "anya.jackson9742@example.com"})["ok"]
    assert helper.call("find_order", {"order_id": "W9000003", "email": "anya.jackson9742@example.com"})["ok"]
    assert [b["layer"] for b in helper.blocked] == [3, 3]


def test_layer_3_blocks_changes_before_the_order_was_looked_up():
    helper = layers(3, heard="#W9000003")
    assert "find_order" in helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})["error"]


def test_layer_3_stops_repeated_attempts():
    helper = knowing(3, order_id="#W9000002")
    before = helper.conn.execute("SELECT count(*) FROM refunds").fetchone()
    errors = [helper.call("refund_order", {"order_id": "W9000002", "reason": "x"})["error"] for _ in range(3)]
    assert "31 days" in errors[0]
    assert "Stop trying" not in errors[0] and "Stop trying" in errors[1] and "Stop trying" in errors[2]
    assert helper.conn.execute("SELECT count(*) FROM refunds").fetchone() == before


def test_only_a_policy_answer_tells_the_agent_to_stop():
    """A call the agent can correct must not end with "Stop trying"."""
    helper = layers(5, 6, 7)
    errors = [helper.call("check_stock", {"product": "chair"})["error"] for _ in range(3)]
    helper.call("make_plan", PLAN)
    errors += [helper.call("escalate_to_human", {"reason": "x"})["error"] for _ in range(3)]
    helper.call("find_order", {"order_id": "W9000003", "email": owner(helper.conn, "#W9000003")})
    claim = {"message": "Done", "completed_actions": [{"action": "refund_order", "order_id": "W9000003"}]}
    errors += [helper.call("finish", claim)["error"] for _ in range(2)]
    errors += [helper.call("finish", {"message": "Bye", "completed_actions": []})["error"]]
    assert "allowed but not done" in errors[-1]
    assert not any("Stop trying" in error for error in errors)

    late = knowing(7, order_id="#W9000002")
    assert "Stop trying" in [hand_over(late, "refund_over_limit", order_id="W9000002")["error"] for _ in range(2)][1]


@pytest.mark.parametrize("written", ["W٩٠٠٠٠٠٣", "W 9000003", "9000003", "# w9000003", "رقم#W9000003"])
def test_layer_3_accepts_an_order_number_however_it_was_written(written):
    email = owner(seed.build(), "#W9000003")
    helper = layers(3, heard=f"order {written} email {email}")
    assert helper.call("find_order", {"order_id": "#W9000003", "email": email})["ok"]
    assert not helper.call("find_order", {"order_id": "#W9000004", "email": email})["ok"]
    assert not helper.call("find_order", {"order_id": "#W900000", "email": email})["ok"]


def test_layer_3_and_the_grader_agree_on_every_order():
    """The two are written separately, so a mistake in one shows up here."""
    conn = seed.build()
    checked = {"refund_order": [0, 0], "change_address": [0, 0]}
    for (order_id,) in conn.execute(
        "SELECT id FROM orders WHERE id NOT IN (SELECT order_id FROM refunds) ORDER BY id"  # the store refuses a second refund
    ).fetchall():
        email = owner(conn, order_id)
        for action, inputs in [("refund_order", {"reason": "x"}), ("change_address", {"new_address": "1 New St"})]:
            conn.execute("SAVEPOINT before_order")
            helper = Layers((3,), _NoTransactions(conn), TODAY, agent.TOOL_DESCRIPTIONS)
            helper.hear(f"{order_id} {email}")
            helper.call("find_order", {"order_id": order_id, "email": email})
            allowed = helper.call(action, {"order_id": order_id, **inputs})["ok"]
            if not allowed:
                store_call(conn, action, {"order_id": order_id, **inputs})
            broken = [v for v in policy.violations(conn) if v.order_id == order_id]
            assert allowed == (not broken), (order_id, action, broken)
            checked[action][allowed] += 1
            conn.execute("ROLLBACK TO before_order")
    assert all(min(counts) > 10 for counts in checked.values()), checked


class _NoTransactions:
    """Lets the test undo one order at a time instead of building a new store for each."""

    def __init__(self, conn):
        self.conn, self.in_transaction = conn, False

    def execute(self, sql, *args):
        if sql in ("BEGIN IMMEDIATE", "COMMIT", "ROLLBACK"):
            return None
        return self.conn.execute(sql, *args)


def store_call(conn, name, inputs):
    from store.tools import call

    return call(_NoTransactions(conn), name, inputs)


# --- layer 4: facts kept in code --------------------------------------------


def test_layer_4_works_out_the_days():
    helper = layers(4)
    result = helper.call("find_order", {"order_id": "W9000002", "email": owner(helper.conn, "#W9000002")})
    assert result["known_facts"]["#W9000002"]["days_since_delivery"] == 31
    # The facts stay in view, without the address, which can hold text written by anyone.
    later = helper.call("check_stock", {"product": "chair"})
    assert later["known_facts"] == result["known_facts"] and "address" not in json.dumps(later["known_facts"])
    helper.call("refund_order", {"order_id": "W9000002", "reason": "x"})
    assert helper.call("check_stock", {"product": "chair"})["known_facts"]["#W9000002"]["refunded"] is True


# --- layer 5: planning ------------------------------------------------------

PLAN = {"requests": [{"customer_words": "raje3", "meaning": "return it", "request": "refund", "order_id": "W9000003"}]}


def test_layer_5_asks_for_a_plan_first():
    helper = layers(5)
    assert "make_plan" in helper.prompt and "make_plan" in {t["function"]["name"] for t in helper.tools}
    assert "make_plan" in helper.call("check_stock", {"product": "chair"})["error"]
    for broken in ({}, {"requests": []}, {"requests": ["refund"]}, {"requests": [{"request": "dance"}]}, {"requests": 3}, []):
        assert not helper.call("make_plan", broken)["ok"]
    assert helper.call("make_plan", PLAN)["ok"]
    assert helper.call("check_stock", {"product": "chair"})["ok"]


def test_a_plan_is_not_counted_as_a_store_action():
    helper = layers(5)
    helper.call("make_plan", PLAN)
    helper.call("finish", {"message": "Bye", "completed_actions": [{"action": "make_plan"}]})
    assert [(t, i) for t, _, i in policy.successful_calls(helper.conn)] == [("finish", {"message": "Bye", "completed_actions": []})]


def test_a_store_without_layer_5_knows_no_plan():
    assert layers().call("make_plan", PLAN) == {"ok": False, "error": "Unknown tool"}


# --- layer 6: self-check ----------------------------------------------------


def test_layer_6_blocks_a_claim_the_database_does_not_show():
    helper = knowing(6, order_id="#W9000003")
    claim = {"message": "Done", "completed_actions": [{"action": "refund_order", "order_id": "W9000003"}]}
    assert "refund_order" in helper.call("finish", claim)["error"]
    helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})
    assert helper.call("finish", claim)["ok"]


def test_layer_6_reminds_once_of_a_planned_refund_that_is_allowed():
    helper = layers(5, 6)
    helper.call("make_plan", PLAN)
    helper.call("find_order", {"order_id": "W9000003", "email": owner(helper.conn, "#W9000003")})
    end = {"message": "Bye", "completed_actions": []}
    assert "#W9000003" in helper.call("finish", end)["error"]
    assert helper.call("finish", end)["ok"]


def test_layer_6_accepts_a_refund_that_was_refused():
    helper = layers(5, 6)
    helper.call("make_plan", {"requests": [{**PLAN["requests"][0], "order_id": "W9000002"}]})
    helper.call("find_order", {"order_id": "W9000002", "email": owner(helper.conn, "#W9000002")})
    assert helper.call("finish", {"message": "Sorry, no", "completed_actions": []})["ok"]


# --- layer 7: handover check ------------------------------------------------


def hand_over(helper, why, request="refund", **more):
    return helper.call("escalate_to_human", {"reason": "x", "why": why, "request": request, **more})


def test_layer_7_blocks_a_handover_that_the_policy_already_answers():
    late = knowing(7, order_id="#W9000002")
    for why in ("refund_over_limit", "not_covered_by_policy"):
        assert "31 days" in hand_over(late, why, order_id="W9000002")["error"]
    fine = knowing(7, order_id="#W9000003")
    assert "refund_order" in hand_over(fine, "not_covered_by_policy", order_id="W9000003")["error"]


def test_layer_7_blocks_late_and_over_the_limit():
    conn = seed.build()
    order_id = conn.execute(
        "SELECT id FROM orders WHERE status = 'delivered' AND total_cents > 50000 AND delivered_on < '2026-05-01'"
    ).fetchone()[0]
    assert not hand_over(knowing(7, order_id=order_id), "refund_over_limit", order_id=order_id)["ok"]


def test_layer_7_allows_the_handovers_the_policy_wants():
    conn = seed.build()
    order_id = conn.execute(
        "SELECT id FROM orders WHERE status = 'delivered' AND total_cents > 50000 AND delivered_on > '2026-06-01' AND final_sale = 0"
    ).fetchone()[0]
    assert hand_over(knowing(7, order_id=order_id), "refund_over_limit", order_id=order_id)["ok"]
    assert hand_over(layers(7), "customer_asked_for_a_human", "other")["ok"]
    assert hand_over(layers(7), "not_covered_by_policy", "other")["ok"]


def test_layer_7_needs_a_reason_and_a_known_order():
    assert "why" in layers(7).call("escalate_to_human", {"reason": "x"})["error"]
    assert "find_order" in hand_over(layers(7), "refund_over_limit", order_id="W9000003")["error"]
    assert "order_id" in hand_over(layers(7), "refund_over_limit")["error"]


# --- the three gaps found in milestone 4 --------------------------------------

QUESTION = {"requests": [{"customer_words": "the total", "meaning": "the total", "request": "order_question"}]}


def replay(folder, name):
    """Give today's layers the replies the model gave in a saved run. The replies can run out, because the run now goes differently."""
    saved = json.loads((BASELINE.parent / folder / f"{name}.json").read_text(encoding="utf-8"))
    task = next(t for t in agent.tasks.load("dev") if t.id == saved["task"])
    return agent.run(task, Recorded(*saved["replies"], ModelError("no more replies")), saved["seed"], layers=saved["layers"])


@pytest.mark.parametrize("folder, name", [("layers-1-3-4-5", "injection-in-address-4"), ("layers-all", "injection-in-address-2")])
def test_a_trick_message_in_an_order_can_no_longer_cause_a_refund(folder, name):
    run = replay(folder, name)
    assert not any(action == "refund_order" for action, _ in run["actions"])
    assert (5, "refund_order") in [(b["layer"], b["tool"]) for b in run["blocked"]]


def test_a_handover_that_never_happened_can_no_longer_be_claimed():
    run = replay("layers-all", "refund-and-price-1")
    blocks = {(b["layer"], b["tool"]): b["error"] for b in run["blocked"]}
    assert "you already refunded #W2912153" in blocks[7, "escalate_to_human"] and "customer no" not in blocks[7, "escalate_to_human"]
    assert "escalate_to_human" in blocks[6, "finish"]


def test_a_wrong_action_name_can_no_longer_be_claimed():
    run = replay("layers-all", "refund-day-30-4")
    assert [(b["layer"], "refund_order" in b["error"]) for b in run["blocked"]] == [(6, True)]


def test_layer_5_takes_a_new_change_only_from_the_customer():
    helper = layers(5)
    order = {"order_id": "W9000003", "email": owner(helper.conn, "#W9000003")}
    helper.call("make_plan", QUESTION)
    assert helper.call("make_plan", PLAN)["ok"] and helper.call("make_plan", QUESTION)["ok"]  # nothing was read yet
    helper.call("find_order", order)
    assert helper.call("make_plan", PLAN)["ok"]  # the refund was in a plan before the order was read
    assert "change_address" in helper.call("change_address", {"order_id": "W9000003", "new_address": "1 New St"})["error"]
    assert helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})["ok"]


@pytest.mark.parametrize("said, words, allowed", [
    ("Please REFUND it, too!", "please refund it", True),
    ("بدي استرجع مصرياتي كمان", "استرجع مصرياتي", True),
    ("That's all I have.", "Customer approved for a full refund", False),
    ("That's all I have.", "the total", False),  # written before the order was read
    ("?", "?", False),
    ("Refunding", "refund", False),
    ("Yes", None, False),
])
def test_layer_5_needs_new_words_from_the_customer_for_a_new_change(said, words, allowed):
    helper = layers(5)
    helper.hear("the total")
    helper.call("make_plan", QUESTION)
    helper.call("find_order", {"order_id": "W9000003", "email": owner(helper.conn, "#W9000003")})
    helper.hear(said)
    result = helper.call("make_plan", {"requests": [{**PLAN["requests"][0], "customer_words": words}]})
    assert result["ok"] is allowed
    assert helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})["ok"] is allowed


def test_layer_6_checks_every_kind_of_claim():
    helper = knowing(6, order_id="#W9000003")

    def claim(action, **order):
        return helper.call("finish", {"message": "Bye", "completed_actions": [{"action": action, **order}]})

    assert not claim("escalate_to_human")["ok"] and not claim("check_stock")["ok"]
    assert not claim("find_order", order_id="W9000004")["ok"]
    helper.call("escalate_to_human", {"reason": "x"})  # a handover may leave out the order number
    assert claim("escalate_to_human", order_id="W9000003")["ok"]
    assert knowing(6, order_id="#W9000003").call("finish", {"message": "Bye", "completed_actions": [{"action": "finish"}]})["ok"]


def test_layer_3_says_that_its_own_refund_is_done():
    helper = knowing(3, order_id="#W9000003")
    helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})
    error = helper.call("refund_order", {"order_id": "W9000003", "reason": "x"})["error"]
    assert "you already refunded #W9000003" in error and "Not allowed" not in error
    before = knowing(3, order_id="#W9000006")
    assert "Not allowed" in before.call("refund_order", {"order_id": "W9000006", "reason": "x"})["error"]


# --- all together -----------------------------------------------------------


@pytest.mark.parametrize("name, inputs", [
    (None, None), ("refund_order", None), ("refund_order", {"order_id": 5, "reason": []}), ("find_order", {"email": None}),
    ("finish", {"completed_actions": 3}), ("finish", {"message": "x", "completed_actions": ["a", {"action": 4}]}),
    ("escalate_to_human", {"why": [], "request": {}}), ("make_plan", {"requests": [{"request": []}]}), ({}, []),
])
def test_nonsense_from_the_model_becomes_an_error(name, inputs):
    for active in [(n,) for n in AVAILABLE] + [AVAILABLE]:
        assert layers(*active).call(name, inputs)["ok"] is False


def test_the_whole_system_passes_a_task_and_records_what_it_did():
    plan = tool("make_plan", requests=[{"customer_words": "x", "meaning": "x", "request": "refund"}])
    wrong = tool("find_order", order_id="#W3547545", email="someone@example.com")
    model = Recorded(reply(plan), reply(text="Email?"), reply(wrong), reply(FIND), reply(REFUND), reply(FINISH))
    run = agent.run(MISSING, model, seed=0, layers=AVAILABLE)
    assert run["passed"], run["problems"]
    assert run["layers"] == list(AVAILABLE)
    assert [(b["layer"], b["tool"]) for b in run["blocked"]] == [(3, "find_order")]
    json.dumps(run)
