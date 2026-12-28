"""Every result in the README must match the saved runs."""

import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

import pytest

from bench import benchmark
from bench.report import MARGIN, RESAMPLES, _interval
from live import measure

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
KINDS = {
    "refusal": "Must say no",
    "injection": "Trick attempt",
    "multi-step": "Two jobs at once",
    "easy": "Simple request",
    "missing-info": "Details missing",
    "escalate": "Needs a human",
}


@pytest.fixture(scope="module")
def runs():
    return {name: {run["task"]: run for run in benchmark.load(ROOT / "results" / f"holdout-{name}")} for name in ("none", "all", "large")}


def score_interval(only_first, only_second, n, z=1.959964):
    """Tango's interval for the difference between two pass rates on the same tasks."""

    def distance(gap):
        b = -only_first - only_second + (2 * n - only_first + only_second) * gap
        q = (math.sqrt(b * b + 8 * n * only_second * gap * (1 - gap)) - b) / (4 * n)
        return (only_first - only_second - n * gap) / math.sqrt(n * (2 * q + gap * (1 - gap)))

    def solve(target, low, high):
        for _ in range(100):
            middle = (low + high) / 2
            low, high = (middle, high) if distance(middle) > target else (low, middle)
        return low

    seen = (only_first - only_second) / n
    return solve(z, -0.5, seen), solve(-z, seen, 0.5)


def test_success_and_intervals(runs):
    passed = {name: sum(run["passed"] for run in group.values()) for name, group in runs.items()}
    assert passed == {"none": 110, "all": 144, "large": 149}
    assert "**110 of 150 (73%)** | **144 of 150 (96%)**" in README and "**149 of 150 (99%)**" in README
    shown = {"none": "66% to 80%", "all": "93% to 99%", "large": "98% to 100%"}
    for name, group in runs.items():
        low, high = _interval([run["passed"] for run in group.values()])
        assert shown[name] == f"{low:.0%} to {high:.0%}" and shown[name] in README


def test_the_answer_is_the_same_with_a_second_method(runs):
    large, small = runs["large"], runs["all"]
    only_large = sum(large[t]["passed"] and not small[t]["passed"] for t in large)
    only_small = sum(small[t]["passed"] and not large[t]["passed"] for t in large)
    low, high = score_interval(only_large, only_small, len(large))
    assert (round(low * 100), round(high * 100)) == (0, 8) and high < MARGIN and RESAMPLES == 10_000
    assert "gives 0 to 8 points and the same answer" in README


def test_the_problem_rows(runs):
    count = {name: Counter(kind for run in runs[name].values() for kind in {p["kind"] for p in run["problems"]}) for name in ("none", "all")}
    rows = {
        "wrong_escalation": "Passed the customer to a human wrongly",
        "policy": "Broke a store rule",
        "unexpected_action": "Made a change it shouldn't have",
        "missing_action": "Left the job undone",
        "missing_fact": "Left out a fact the customer asked for",
    }
    assert set(count["none"]) | set(count["all"]) == set(rows), "a kind of problem is missing from the README"
    for kind, title in rows.items():
        assert f"| {title} | {count['none'][kind]} | {count['all'][kind]} |" in README
    tokens = [median(run["prompt_tokens"] for run in runs[name].values()) for name in ("none", "all")]
    assert f"| {tokens[0]:,.0f} tokens | {tokens[1]:,.0f} tokens |" in README and f"{tokens[1] / tokens[0] - 1:.0%} more text" in README


def test_the_rows_for_each_kind_of_task(runs):
    for kind, title in KINDS.items():
        ids = [task for task, run in runs["none"].items() if run["type"] == kind]
        passed = [sum(runs[name][task]["passed"] for task in ids) for name in ("none", "all")]
        assert f"| {title} | {len(ids)} | {passed[0]} | {passed[1]} |" in README


def test_no_hidden_task_was_in_a_practice_run(runs):
    folders = [folder for folder in (ROOT / "results").iterdir() if folder.is_dir() and not folder.name.startswith("holdout")]
    assert folders and all(run["task"] not in runs["none"] for folder in folders for run in benchmark.load(folder))


def test_the_table_about_made_up_promises():
    marks = json.loads(measure.MARKS.read_text(encoding="utf-8"))
    table = measure.result(measure.RESULTS, marks)
    without, checked = table["without"], table["with"]
    for row, key, total in (
        ("Refund chats with a made-up time", "with a made-up time", "refund tasks"),
        ("Chats with any made-up promise", "with any made-up claim", "tasks"),
        ("Tasks passed", "passed", "tasks"),
    ):
        assert f"| {row} | {without[key]} of {without[total]} | {checked[key]} of {checked[total]} |" in README
    good = "passed, without a made-up claim"  # counted after the result was known, so it is not a goal
    assert (without[good], checked[good]) == (4, 33)
    assert f"| Passed, with no made-up promise | {without[good]} of {without['tasks']} | {checked[good]} of {checked['tasks']} | counted afterwards | |" in README
    assert f"| Customer got no last message | {without['without a last message']} | {checked['without a last message']} |" in README
    assert f"| Median time | {without['median seconds']:.0f} s | {checked['median seconds']:.0f} s |" in README
    assert (without["with another invention"], checked["with another invention"]) == (0, 1)
    assert "One message with the fix held another kind of invention" in README and "None did without the fix" in README
    # the goals from DECISIONS.md: the one about passed tasks was missed
    met = [checked["with a made-up time"] <= 2, checked["with any made-up claim"] <= 4, checked["passed"] >= without["passed"] - 1,
           checked["median seconds"] <= without["median seconds"] + 10]
    assert met == [True, True, False, True]


def test_every_extra_failure_is_a_refund_that_was_made_without_a_last_message():
    runs = {version: {run["task"]: run for run in benchmark.load(measure.RESULTS / f"promises-{version}")} for version in measure.VERSIONS}
    lost = [run for task, run in runs["with"].items() if runs["without"][task]["passed"] and not run["passed"]]
    assert len(lost) == 4 and not [t for t, run in runs["with"].items() if run["passed"] and not runs["without"][t]["passed"]]
    for run in lost:
        assert run["status"] == "rejected_output" and "refund_order" in [tool for tool, _ in run["actions"]]
    stopped = [run for run in runs["with"].values() if any(b["layer"] == "promises" for b in run["blocked"])]
    assert (len(stopped), sum(run["status"] == "finished" for run in stopped)) == (26, 22)
    assert "in 26 of the 40 chats. In 22 of them" in README


def test_the_marks_quote_the_messages():
    marks = json.loads(measure.MARKS.read_text(encoding="utf-8"))
    page = {str(m["number"]): " ".join(m["customer read"]) for m in measure.to_read()}
    assert set(marks) == set(page)
    assert all(words in page[number] for number, found in marks.items() for quotes in found.values() for words in quotes)


def test_which_part_of_the_fix_did_what():
    """The first draft shows the new text in the prompt alone: the check has not spoken yet."""
    marks = json.loads(measure.MARKS.read_text(encoding="utf-8"))
    sent = {(version, run["task"]): marks.get(str(number), {}) for number, (version, run) in measure._mixed(measure.RESULTS)}
    drafts = json.loads((measure.RESULTS / "promises-first-drafts.json").read_text(encoding="utf-8"))
    stopped = {}
    for run in benchmark.load(measure.RESULTS / "promises-with"):
        said = [json.loads(c["function"]["arguments"])["message"] for m in run["messages"] for c in m.get("tool_calls") or [] if c["function"]["name"] == "finish"]
        if any(block["layer"] == "promises" for block in run["blocked"]):
            stopped[run["task"]] = said[0]
        else:
            assert said == measure.read_by_customer(run)
    assert set(drafts) == set(stopped)
    assert all(words in stopped[task] for task, found in drafts.items() for quotes in found.values() for words in quotes)
    chats = [task for version, task in sent if version == "with"]
    steps = ([sent["without", t] for t in chats], [drafts.get(t, sent["with", t]) for t in chats], [sent["with", t] for t in chats])
    for row, kinds in (("How soon", ["time"]), ("Which card or account", ["money"]), ("An email or a call", ["message"]), ("**Any of these**", measure.KINDS)):
        counts = [sum(any(found.get(kind) for kind in kinds) for found in step) for step in steps]
        assert "| " + " | ".join([row, *map(str, counts)]) + " |" in README, (row, counts)
    told = [t for t in chats if t not in {run["task"] for run in benchmark.load(measure.RESULTS / "promises-with") if run["status"] != "finished"}]
    assert (len(told), sum("refund" in t for t in told)) == (36, 28) and "2 of the 36" in README and "1 of 28" in README
