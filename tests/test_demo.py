"""The demo page must show the saved runs, all of them, and nothing the large model wrote."""

import json
import re

import pytest

from bench import benchmark, tasks
from docs import build
from live import measure


@pytest.fixture(scope="module")
def data():
    return build.build()


def test_the_published_file_matches_the_saved_runs(data):
    assert build.PAGE_DATA.read_text(encoding="utf-8") == build.text(data), "run: uv run python -m docs.build"


def test_every_hidden_case_is_shown_once(data):
    assert [case["id"] for case in data["cases"]] == [task.id for task in tasks.load("holdout")]
    assert len(data["cases"]) == 150


@pytest.mark.parametrize("key, name", [("none", "holdout-none"), ("all", "holdout-all")])
def test_scores_on_the_page_are_the_saved_scores(data, key, name):
    runs = benchmark.load(build.RESULTS / name)
    assert data["scores"][key]["passed"] == sum(run["passed"] for run in runs) == sum(case[key]["passed"] for case in data["cases"])


def test_every_blocked_call_is_shown_with_its_layer(data):
    runs = benchmark.load(build.RESULTS / "holdout-all")
    shown = sum("layer" in step for case in data["cases"] for step in case["all"]["steps"])
    assert shown == sum(len(run["blocked"]) for run in runs)


def test_the_large_models_words_are_not_published():
    for run in benchmark.load(build.RESULTS / "holdout-large"):
        assert run["messages"] == run["replies"] == run["blocked"] == [] and run["error"] is None


def test_a_message_cannot_end_the_script_early():
    text = build.text({"message": "</script><script>alert(1)</script>"})
    assert "</" not in text
    assert json.loads(text.removeprefix("const DATA = ").removesuffix(";\n"))["message"].startswith("</script>")


@pytest.mark.parametrize("name, promised, refunds", [("holdout-none", 26, 43), ("holdout-all", 21, 40)])
def test_the_count_of_invented_refund_times(name, promised, refunds):
    """The README and the page give these numbers. The grader does not look for such promises."""
    days = re.compile(r"(?:business|working) days|\d+\s*(?:-|–|to)\s*\d+\s*days|few days|أيام عمل")
    runs = [run for run in benchmark.load(build.RESULTS / name) if any(action[0] == "refund_order" for action in run["actions"])]
    said = [" ".join(step["text"] if "who" in step else step["inputs"] for step in build.steps(run) if step.get("who") == "agent" or step.get("tool") == "finish") for run in runs]
    assert (sum(bool(days.search(text)) for text in said), len(runs)) == (promised, refunds)


def test_the_chats_about_promises_are_the_saved_ones(data):
    shown, table = data["promises"], measure.result(build.RESULTS, json.loads(measure.MARKS.read_text(encoding="utf-8")))
    assert shown["result"] == table
    assert [chat["id"] for chat in shown["chats"]] == [task.id for task in tasks.load("promises")] and len(shown["chats"]) == 40

    def made_up(row):
        return sum(any(chat[row] and chat[row]["quotes"].get(kind) for kind in measure.KINDS) for chat in shown["chats"])

    assert [made_up("without"), made_up("draft"), made_up("sent")] == [35, 28, 2]
    assert "| **Any of these** | 35 | 28 | 2 |" in (build.RESULTS.parent / "README.md").read_text(encoding="utf-8")
    assert (made_up("without"), made_up("sent")) == (table["without"]["with any made-up claim"], table["with"]["with any made-up claim"])
    assert sum(chat["sent"] is None for chat in shown["chats"]) == table["with"]["without a last message"]
    assert sum(chat["stopped"] for chat in shown["chats"]) == 26
    for chat in shown["chats"]:
        for row in ("without", "draft", "sent"):
            assert chat[row] is None or all(words in chat[row]["text"] for quotes in chat[row]["quotes"].values() for words in quotes)
