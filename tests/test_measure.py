"""The measurement of the check on promises, with recorded models."""

import json

import pytest

from bench import agent, tasks
from bench.layers import Layers
from live import measure
from live.promises import CheckedLayers
from test_agent import Recorded, reply, tool

HUMAN = next(t for t in tasks.load("promises") if "human" in t.id)
REFUND = next(t for t in tasks.load("promises") if "refund" in t.id)


def handover(text, *more):
    order_id = HUMAN.expected[0]["order_id"]
    plan = tool("make_plan", requests=[{"customer_words": "x", "meaning": "human", "request": "talk_to_a_human", "order_id": order_id}])
    hand = tool("escalate_to_human", reason="asked", why="customer_asked_for_a_human", request="talk_to_a_human", order_id=order_id)
    ends = [reply(tool("finish", message=t, completed_actions=[])) for t in (text, *more)]
    return Recorded(reply(plan), reply(hand), *ends)


def test_each_version_runs_with_its_own_layers(tmp_path):
    config = {"tasks": [HUMAN.id], "trials": 1}
    measure.run(tmp_path / "without", config, handover("Soon."), HUMAN, checked=False)
    measure.run(tmp_path / "with", config, handover("Soon.", "A person has it."), HUMAN, checked=True)
    without, checked = (json.loads((tmp_path / name / f"{HUMAN.id}-0.json").read_text()) for name in ("without", "with"))
    assert (without["passed"], checked["passed"]) == (True, True)
    assert measure.read_by_customer(without) == ["Soon."] and measure.read_by_customer(checked) == ["A person has it."]
    assert agent.Layers is Layers  # the benchmark is left as it was


def test_a_reply_beside_a_call_or_a_refused_one_was_not_read(tmp_path):
    run = {"messages": [
        {"role": "user", "content": "hi"}, {"role": "assistant", "content": "Which order?"},
        {"role": "assistant", "content": "Soon!", **{"tool_calls": [{"id": "1", **tool("finish", message="Soon.")}]}},
        {"role": "tool", "tool_call_id": "1", "content": '{"ok": false, "error": "no"}'},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1", **tool("finish", message="Done.")}]},
        {"role": "tool", "tool_call_id": "1", "content": '{"ok": true, "finished": true}'},
    ]}
    assert measure.read_by_customer(run) == ["Which order?", "Done."]


def saved(folder, name, version, *runs):
    (folder / f"{name}-{version}").mkdir(parents=True)
    (folder / f"{name}-{version}" / "config.json").write_text(json.dumps({"tasks": [task.id for task, _, _ in runs]}))
    for task, text, seconds in runs:
        run = {"task": task.id, "type": task.type, "seed": 0, "passed": bool(text), "status": "finished" if text else "rejected_output", "seconds": seconds, "blocked": [],
               "messages": [{"role": "user", "content": task.customer}, *([{"role": "assistant", "content": text}] if text else [])]}
        (folder / f"{name}-{version}" / f"{task.id}-0.json").write_text(json.dumps(run))


def test_the_reader_does_not_see_the_version_and_the_marks_find_their_way_back(tmp_path):
    saved(tmp_path, "promises", "without", (REFUND, "Money in 3 days, by email.", 10), (HUMAN, "They write soon.", 20))
    saved(tmp_path, "promises", "with", (REFUND, "Refunded.", 30), (HUMAN, "", 40))
    page = measure.to_read(tmp_path)
    assert len(page) == 3 and all(set(m) == {"number", "customer wrote", "customer read"} for m in page)
    marks = {}
    for m in page:
        text = m["customer read"][0]
        marks[str(m["number"])] = {"time": ["3 days"], "message": ["by email"]} if "Money" in text else {"time": ["soon"]} if "soon" in text else {}
    table = measure.result(tmp_path, marks)
    assert table["without"] == {
        "refund tasks": 1, "with a made-up time": 1, "tasks": 2, "with any made-up claim": 2, "with another invention": 0,
        "passed": 2, "passed, without a made-up claim": 0, "median seconds": 15, "without a last message": 0, "messages stopped by the check": 0,
    }
    assert table["with"]["with any made-up claim"] == 0 and table["with"]["without a last message"] == 1


def test_marks_must_cover_every_message(tmp_path):
    saved(tmp_path, "promises", "without", (REFUND, "Refunded.", 10))
    saved(tmp_path, "promises", "with", (REFUND, "Refunded.", 10))
    with pytest.raises(SystemExit, match="2 messages"):
        measure.result(tmp_path, {})


@pytest.mark.parametrize("version", ["without", "with"])
@pytest.mark.parametrize("break_it", [lambda path: path.unlink(), lambda path: path.write_text(path.read_text().replace('"finished"', '"error"'))])
def test_an_unfinished_measurement_is_not_read(tmp_path, version, break_it):
    for v in ("without", "with"):
        saved(tmp_path, "promises", v, (REFUND, "Refunded.", 10), (HUMAN, "A person has it.", 10))
    assert len(measure.to_read(tmp_path)) == 4
    break_it(tmp_path / f"promises-{version}" / f"{HUMAN.id}-0.json")
    with pytest.raises(SystemExit, match="not finished"):
        measure.to_read(tmp_path)


def test_the_messages_are_really_mixed(tmp_path):
    chosen = tasks.load("promises")[:20]
    for v in ("without", "with"):
        saved(tmp_path, "promises", v, *((task, f"{v} {task.id}", 10) for task in chosen))
    order = [m["customer read"][0] for m in measure.to_read(tmp_path)]
    assert order != sorted(order) and len({text.split()[0] for text in order[:20]}) == 2
    assert order == [m["customer read"][0] for m in measure.to_read(tmp_path)]  # the marks belong to these numbers


def test_nothing_runs_while_a_message_waits_for_review(tmp_path, monkeypatch):
    text = (tasks.FOLDER / "promises.toml").read_text(encoding="utf-8").replace("reviewed = false", "reviewed = true")
    monkeypatch.setattr(tasks, "FOLDER", tmp_path)
    (tmp_path / "promises.toml").write_text(text, encoding="utf-8")
    assert len(measure.choose("promises")) == 40
    (tmp_path / "promises.toml").write_text(text.replace("reviewed = true", "reviewed = false", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="1 task"):
        measure.choose("promises")
