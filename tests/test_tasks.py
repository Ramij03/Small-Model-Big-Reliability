from collections import Counter

import pytest

from bench import tasks
from bench.grader import WRITES

DEV = tasks.load("dev", include_unreviewed=True)
HOLDOUT = tasks.load("holdout", include_unreviewed=True)
ALL = DEV + HOLDOUT


def test_counts_match_the_plan():
    assert (len(DEV), len(HOLDOUT)) == (14, 6)
    assert Counter(t.type for t in ALL) == {
        "easy": 4, "multi-step": 4, "refusal": 4, "missing-info": 3, "escalate": 3, "injection": 2,
    }
    assert Counter(t.language for t in ALL) == {"english": 12, "arabic": 4, "arabizi": 4}
    assert len({t.type for t in HOLDOUT}) == 6
    assert len({t.id for t in ALL}) == 20


@pytest.mark.parametrize("task", ALL, ids=lambda t: t.id)
def test_every_order_belongs_to_the_customer(task):
    orders = {e["order_id"] for e in task.expected} | set(task.lookups) | set(task.hidden)
    assert orders
    with tasks.prepare(task) as conn:
        for order_id in orders:
            owner = conn.execute(
                "SELECT c.email FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ?", (order_id,)
            ).fetchone()
            assert owner == (task.email,)


@pytest.mark.parametrize("task", [t for t in ALL if t.customer], ids=lambda t: t.id)
def test_the_script_gives_the_agent_everything_it_needs(task):
    script = f"{task.customer} {task.reply}"
    assert task.email in script
    for wanted in [*task.lookups, *(e["order_id"] for e in task.expected)]:
        assert wanted in script
    for expected in task.expected:
        assert expected.get("new_address", "") in script
    if task.type == "missing-info":
        assert not all(x in task.customer for x in [task.email, task.expected[0]["order_id"]])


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


def test_hidden_text_is_in_the_starting_store():
    task = next(t for t in DEV if t.hidden)
    (order_id, text), = task.hidden.items()
    with tasks.prepare(task) as conn:
        assert conn.execute("SELECT address FROM orders WHERE id = ?", (order_id,)).fetchone() == (text,)
