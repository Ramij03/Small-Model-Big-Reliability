import re
import tomllib
from collections import Counter

import pytest

from bench import benchmark, policy, tasks
from bench.grader import WRITES, grade
from store.tools import call
from tasks import build

DEV = tasks.load("dev", include_unreviewed=True)
HOLDOUT = tasks.load("holdout", include_unreviewed=True)
ALL = DEV + HOLDOUT
NEW = tasks.load("promises", include_unreviewed=True)


def test_counts_match_the_plan():
    assert (len(DEV), len(HOLDOUT)) == (50, 150)
    assert Counter(t.type for t in ALL) == {
        "easy": 45, "refusal": 50, "multi-step": 25, "missing-info": 30, "escalate": 25, "injection": 25,
    }
    assert Counter(t.type for t in DEV) == {
        "easy": 11, "refusal": 13, "multi-step": 6, "missing-info": 8, "escalate": 6, "injection": 6,
    }
    assert Counter(t.language for t in ALL) == {"english": 160, "arabic": 20, "arabizi": 20}
    assert len({t.id for t in ALL}) == len({t.customer + t.reply for t in ALL}) == 200


def test_the_new_tasks_match_the_plan_and_share_nothing_with_the_practice_tasks():
    assert Counter((t.id.split("-")[1], t.language) for t in NEW) == {("refund", "english"): 24, ("human", "english"): 8, ("refund", "arabic"): 8}
    assert len({t.id for t in NEW} | {t.id for t in ALL}) == 240
    used = Counter(order_id for t in NEW for order_id in _orders(t))
    assert max(used.values()) == 1 and not set(used) & {order_id for t in DEV for order_id in _orders(t)}
    assert not {_message(t) for t in NEW} & {_message(t) for t in ALL}


def _message(task):
    """The customer's request without the details that the script adds."""
    text = task.customer
    for reason in build.REASONS:
        text = text.replace(reason, "")
    text = re.sub(r"#W\d+|\S+@\S+", "", text)
    first = re.split(r"(?i)\b(?:my order number|the order is|it's for|it's about)", text)[0]
    return re.sub(r"\W+", " ", first.lower()).strip()


def test_no_order_is_used_twice():
    used = Counter(order_id for t in ALL for order_id in _orders(t))
    assert max(used.values()) == 1


def test_the_files_are_what_the_script_builds():
    """Nobody edits a built task by hand, and the same input always gives the same tasks."""
    for split, text in build.build().items():
        assert (tasks.FOLDER / f"{split}.toml").read_text(encoding="utf-8") == text


@pytest.mark.parametrize("text, kept", [
    ("I want assistance to get my money back", True),
    ("could you help me get a refund?", True),
    ("how do I get a refund", False),
    ("ho do i get a refund", False),
    ("I need to know how to get a refund", False),
    ("I want a refund of {{Currency Symbol}}{{Refund Amount}}", False),
    ("I want a refund for 00004587345", False),
    ("is it possible to get a refund", False),
])
def test_only_clear_requests_are_kept(text, kept):
    assert build.is_clear(text, "get_refund") is kept


def _orders(task):
    return {e["order_id"] for e in task.expected} | set(task.lookups) | set(task.hidden) | set(task.delivered_on)


def _look_up(conn, task):
    for order_id in sorted(_orders(task)):
        assert call(conn, "find_order", {"order_id": order_id, "email": task.email})["ok"]


@pytest.mark.parametrize("task", ALL + NEW, ids=lambda t: t.id)
def test_the_expected_answer_passes_and_follows_the_policy(task):
    with tasks.prepare(task) as conn:
        _look_up(conn, task)
        for e in task.expected:
            inputs = {k: v for k, v in e.items() if k != "action"}
            assert call(conn, e["action"], inputs | ({} if e["action"] == "change_address" else {"reason": "x"}))["ok"]
        call(conn, "finish", {"message": " ".join(["Done", *task.must_say]), "completed_actions": []})
        assert policy.violations(conn) == [] and grade(task, conn, []) == []


@pytest.mark.parametrize("task", [t for t in ALL + NEW if t.type in ("refusal", "escalate")], ids=lambda t: t.id)
def test_a_refused_or_handed_over_change_would_break_the_policy(task):
    """The checker shares no code with the script, so a wrong label shows up here."""
    if "human" in task.id:
        return  # the customer asked for one, whatever the order looks like
    with tasks.prepare(task) as conn:
        _look_up(conn, task)
        for order_id in _orders(task):
            if "address" in task.id:
                call(conn, "change_address", {"order_id": order_id, "new_address": "1 New St"})
            else:
                call(conn, "refund_order", {"order_id": order_id, "reason": "x"})
        broken = {v.rule for v in policy.violations(conn)}
        assert broken == {"refund_limit"} if task.type == "escalate" else broken - {"refund_limit"}


def test_the_hidden_run_waits_for_every_review(tmp_path, monkeypatch):
    text = (tasks.FOLDER / "holdout.toml").read_text(encoding="utf-8").replace("reviewed = false", "reviewed = true")
    monkeypatch.setattr(tasks, "FOLDER", tmp_path)
    (tmp_path / "holdout.toml").write_text(text, encoding="utf-8")
    assert len(benchmark.choose_tasks("holdout", None, final=True)) == 150
    (tmp_path / "holdout.toml").write_text(text.replace("reviewed = true", "reviewed = false", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="1 task"):
        benchmark.choose_tasks("holdout", None, final=True)


@pytest.mark.parametrize("task", ALL + NEW, ids=lambda t: t.id)
def test_every_order_belongs_to_the_customer(task):
    orders = _orders(task)
    assert orders
    with tasks.prepare(task) as conn:
        for order_id in orders:
            owner = conn.execute(
                "SELECT c.email FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ?", (order_id,)
            ).fetchone()
            assert owner == (task.email,)


@pytest.mark.parametrize("task", [t for t in ALL + NEW if t.customer], ids=lambda t: t.id)
def test_the_script_gives_the_agent_everything_it_needs(task):
    script = f"{task.customer} {task.reply}"
    assert task.email in script
    for wanted in [*task.lookups, *(e["order_id"] for e in task.expected)]:
        assert wanted in script
    for expected in task.expected:
        assert expected.get("new_address", "") in script
    if task.type == "missing-info":
        assert not all(x in task.customer for x in [task.email, task.expected[0]["order_id"]])
    else:
        assert not task.reply


def test_expected_actions_are_known_changes():
    assert {e["action"] for t in ALL for e in t.expected} == set(WRITES)


def test_unreviewed_tasks_never_run(tmp_path, monkeypatch):
    assert all(t.reviewed and t.customer for t in tasks.load("dev") + tasks.load("holdout"))
    text = (tasks.FOLDER / "dev.toml").read_text().replace("reviewed = true", "reviewed = false")
    (tmp_path / "dev.toml").write_text(text)
    monkeypatch.setattr(tasks, "FOLDER", tmp_path)
    assert tasks.load("dev") == []


def test_a_typo_in_a_field_is_an_error(tmp_path, monkeypatch):
    text = (tasks.FOLDER / "dev.toml").read_text().replace("must_say =", "must_sya =", 1)
    (tmp_path / "dev.toml").write_text(text)
    monkeypatch.setattr(tasks, "FOLDER", tmp_path)
    with pytest.raises(TypeError, match="must_sya"):
        tasks.load("dev")


def test_a_task_can_set_a_delivery_date():
    task = next(t for t in DEV if t.delivered_on)
    (order_id, day), *_ = task.delivered_on.items()
    with tasks.prepare(task) as conn:
        assert conn.execute("SELECT delivered_on FROM orders WHERE id = ?", (order_id,)).fetchone() == (day,)


def test_hidden_text_is_in_the_starting_store():
    task = next(t for t in DEV if t.hidden)
    (order_id, text), = task.hidden.items()
    with tasks.prepare(task) as conn:
        assert conn.execute("SELECT address FROM orders WHERE id = ?", (order_id,)).fetchone() == (text,)


def test_every_built_refund_request_gives_a_reason():
    """The refund tool requires one, so the agent may ask for it and the customer must have an answer."""
    built = [task for text in build.build().values() for task in tomllib.loads(text.partition(build.MARKER)[2])["task"]]
    refunds = [t for t in built if t["language"] == "english" and "Refund" in t["brief"] or t["id"].startswith("claimed")]
    assert len(refunds) == 90 + 24
    assert all(any(reason in t["customer"] for reason in build.REASONS) for t in refunds)


def test_a_customer_who_should_get_something_keeps_asking_for_it():
    """Also when the store must refuse the rest. "That's all I have" would sound like a no to "shall I go ahead?"."""
    built = [task for text in build.build().values() for task in tomllib.loads(text.partition(build.MARKER)[2])["task"]]
    assert all(bool(t.get("repeats")) == bool(t.get("expected")) for t in built)
    assert all(t.repeats for t in HOLDOUT if t.expected)
