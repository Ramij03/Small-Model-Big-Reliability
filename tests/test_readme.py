"""Every result in the README must match the saved runs."""

import math
from collections import Counter
from pathlib import Path
from statistics import median

import pytest

from bench import benchmark
from bench.report import MARGIN, RESAMPLES, _interval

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
