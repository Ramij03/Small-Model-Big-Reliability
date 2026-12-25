import json

import pytest

from bench import benchmark, report, tasks
from bench.client import ModelError
from test_agent import FIND, FINISH, MISSING, REFUND, Recorded, reply

CONFIG = {"model": "m", "settings": {"temperature": 0}, "tasks": ["a", "b", "c"], "trials": 3, "layers": []}
GOOD = reply(FIND, REFUND, FINISH)
TASK_B = next(t for t in tasks.load("dev") if t.id == "refuse-day-31")


def test_runs_are_saved_and_not_repeated(tmp_path):
    model = Recorded(GOOD, repeat=True)
    benchmark.run_all(tmp_path, CONFIG, model, [MISSING], trials=2)
    assert sorted(p.name for p in tmp_path.glob("*.json")) == ["config.json", f"{MISSING.id}-0.json", f"{MISSING.id}-1.json"]
    assert len(model.sent) == 2
    (tmp_path / f"{MISSING.id}-1.json").unlink()
    benchmark.run_all(tmp_path, CONFIG, model, [MISSING], trials=2)
    assert len(model.sent) == 3
    assert [r["seed"] for r in benchmark.load(tmp_path)] == [0, 1]


def test_broken_characters_can_be_saved(tmp_path):
    benchmark.run_all(tmp_path, CONFIG, Recorded(reply(text="\ud83d"), GOOD), [MISSING], 1)
    assert benchmark.load(tmp_path)[0]["status"] == "finished"


def test_every_task_is_tried_before_any_is_repeated(tmp_path):
    seen = []
    benchmark.run_all(tmp_path, CONFIG, Recorded(GOOD, repeat=True), [MISSING, TASK_B], 2, say=seen.append)
    assert [line.split()[1] for line in seen] == [f"{t.id}-{i}" for i in (0, 1) for t in (MISSING, TASK_B)]


def test_changed_settings_are_refused(tmp_path):
    benchmark.run_all(tmp_path, CONFIG, Recorded(GOOD), [MISSING], 1)
    with pytest.raises(SystemExit, match="settings"):
        benchmark.run_all(tmp_path, {**CONFIG, "model": "other"}, Recorded(GOOD), [MISSING], 2)


def test_failed_connections_are_run_again(tmp_path):
    benchmark.run_all(tmp_path, CONFIG, Recorded(ModelError("down")), [MISSING], 1)
    assert benchmark.load(tmp_path)[0]["status"] == "error"
    benchmark.run_all(tmp_path, CONFIG, Recorded(GOOD), [MISSING], 1)
    assert benchmark.load(tmp_path)[0]["passed"] is True


def test_three_provider_failures_in_a_row_stop_the_benchmark(tmp_path):
    model = Recorded(ModelError("down"), repeat=True)
    with pytest.raises(SystemExit, match="down"):
        benchmark.run_all(tmp_path, CONFIG, model, [MISSING], 5)
    assert len(model.sent) == 3


def test_a_success_resets_the_failure_count(tmp_path):
    down = ModelError("down")
    benchmark.run_all(tmp_path, CONFIG, Recorded(down, down, GOOD, down, down), [MISSING], 5)
    assert len(benchmark.load(tmp_path)) == 5


def test_the_command_records_what_was_run(tmp_path, monkeypatch):
    from bench import __main__ as command

    monkeypatch.setenv("MODEL_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("MODEL_NAME", "m")
    monkeypatch.setenv("MODEL_API_KEY", "secret")
    monkeypatch.setattr("sys.argv", ["bench", "--out", str(tmp_path), "run", "x", "--trials", "2", "--task", MISSING.id])
    command.main()
    config = json.loads((tmp_path / "x/config.json").read_text())
    assert config["fingerprint"] == benchmark.fingerprint("dev")
    assert (config["tasks"], config["trials"], config["model"]) == ([MISSING.id], 2, "m")
    assert not any("secret" in p.read_text() for p in (tmp_path / "x").iterdir())


def test_an_address_that_could_hold_a_key_is_refused(tmp_path, monkeypatch):
    from bench import __main__ as command

    monkeypatch.setenv("MODEL_NAME", "m")
    monkeypatch.setattr("sys.argv", ["bench", "--out", str(tmp_path), "run", "x", "--task", MISSING.id])
    for address in ("http://127.0.0.1:9/v1?api_key=secret", "http://me:secret@127.0.0.1:9/v1"):
        monkeypatch.setenv("MODEL_BASE_URL", address)
        with pytest.raises(SystemExit, match="MODEL_API_KEY"):
            command.main()
    assert not (tmp_path / "x").exists()


def test_layers_are_chosen_on_the_command_line(tmp_path, monkeypatch):
    from bench import __main__ as command

    monkeypatch.setenv("MODEL_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("MODEL_NAME", "m")
    start = ["bench", "--out", str(tmp_path), "run", "x", "--trials", "1", "--task", MISSING.id, "--layers"]
    monkeypatch.setattr("sys.argv", [*start, "3,1"])
    command.main()
    assert json.loads((tmp_path / "x/config.json").read_text())["layers"] == [1, 3]
    assert benchmark.load(tmp_path / "x")[0]["layers"] == [1, 3]
    monkeypatch.setattr("sys.argv", [*start, "2"])
    with pytest.raises(SystemExit):
        command.main()


def test_holdout_needs_an_explicit_flag():
    with pytest.raises(SystemExit, match="holdout"):
        benchmark.choose_tasks("holdout", None, final=False)
    assert [t.id for t in benchmark.choose_tasks("dev", [MISSING.id], final=False)] == [MISSING.id]
    with pytest.raises(SystemExit, match="nope"):
        benchmark.choose_tasks("dev", ["nope"], final=False)
    with pytest.raises(SystemExit, match="without --task"):
        benchmark.choose_tasks("holdout", ["any"], final=True)


def test_fingerprint_changes_with_the_prompt(monkeypatch, tmp_path):
    before = benchmark.fingerprint("dev")
    assert before == benchmark.fingerprint("dev") != benchmark.fingerprint("holdout")
    changed = tmp_path / "x.py"
    changed.write_text("new prompt")
    monkeypatch.setattr(benchmark, "FIXED_FILES", [changed])
    assert benchmark.fingerprint("dev") != before


# --- numbers ----------------------------------------------------------------


def fake(task, seed, passed, *kinds, status="finished", actions=(), language="english", type="easy"):
    return {
        "task": task, "seed": seed, "passed": passed, "status": status, "language": language, "type": type,
        "problems": [{"kind": k, "detail": ""} for k in kinds], "actions": [[a, None] for a in actions],
        "model_calls": 4, "prompt_tokens": 100, "completion_tokens": 10, "seconds": 2.0,
    }


RUNS = [
    fake("a", 0, True), fake("a", 1, True),
    fake("b", 0, True, language="arabic"), fake("b", 1, False, "false_claim", "missing_action", language="arabic"),
    fake("c", 0, False, "wrong_escalation", actions=["escalate_to_human"], type="refusal"),
    fake("c", 1, False, "policy", "unexpected_action", type="refusal"),
    fake("c", 2, None, status="error", type="refusal"),
]


def test_the_grader_and_model_file_are_part_of_the_fingerprint():
    names = {path.name for path in benchmark.FIXED_FILES}
    assert {"agent.py", "client.py", "grader.py", "layers.py", "policy.py", "tasks.py", "tools.py", "policy.md", "Modelfile"} <= names


def test_numbers_match_a_hand_worked_example():
    s = report.summarize(RUNS, trials=2)
    assert (s["runs"], s["errors"], s["tasks"]) == (6, 1, 3)
    assert s["success"] == pytest.approx(0.5)  # tasks score 1, 0.5 and 0
    assert s["always_passed"] == 1
    assert report.summarize(RUNS, trials=3)["always_passed"] == 0  # not every trial was completed
    assert s["share"]["false_claim"] == pytest.approx(1 / 6)
    assert s["share"]["policy"] == pytest.approx(1 / 6)
    assert s["share"]["wrong_escalation"] == pytest.approx(1 / 6)
    assert s["escalated"] == pytest.approx(1 / 6)
    assert s["by_language"] == {"arabic": (0.5, 1), "english": (0.5, 2)}
    assert s["by_type"] == {"easy": (0.75, 2), "refusal": (0.0, 1)}


def test_every_task_weighs_the_same_and_medians_are_medians():
    runs = [fake("a", i, True) for i in range(5)] + [{**fake("b", 0, False), "seconds": 100.0}]
    s = report.summarize(runs, trials=5)
    assert s["success"] == 0.5  # 5 of 6 runs passed, but only one of two tasks
    assert s["medians"]["seconds"] == 2.0


def test_interval_resamples_tasks_not_runs():
    same = [fake(t, i, t < "e") for t in "abcdefgh" for i in range(5)]
    # Eight tasks at 50%: the 2.5% and 97.5% points of a binomial with n = 8 are 1 and 7. At 90% they would be 2 and 6.
    assert report.summarize(same, trials=5)["interval"] == (1 / 8, 7 / 8)
    everything = [fake(t, i, True) for t in "abc" for i in range(2)]
    assert report.summarize(everything, trials=2)["interval"] == (1.0, 1.0)


def test_the_report_can_be_written(tmp_path):
    text = report.render(CONFIG, RUNS)
    assert "50%" in text and "0 of 3" in text and "INCOMPLETE: 6 of 9" in text and "false_claim" in text
    assert "1 run could not be completed" in text


def test_two_versions_are_compared_task_by_task():
    before = [fake("a", i, False, "wrong_escalation") for i in range(2)] + [fake("b", i, True) for i in range(2)]
    after = [fake("a", i, True) for i in range(2)] + [fake("b", i, i == 0, *["policy"] * i) for i in range(2)]
    after[0]["blocked"] = [{"layer": 3, "tool": "refund_order", "inputs": {}, "error": "no"}]
    two = {**CONFIG, "tasks": ["a", "b"], "trials": 2}
    text = report.compare(two, before, {**two, "layers": [1]}, after)
    assert "| a | 0/2 | 2/2 |" in text and "| b | 2/2 | 1/2 |" in text
    assert "| wrong_escalation | 2 | 0 |" in text and "| policy | 0 | 1 |" in text
    assert "+25 points" in text and "-50 to +100" in text  # task differences are +1 and -0.5
    assert "| 3 | 1 |" in text
    assert "INCOMPLETE" not in text
    broken = [*after[:3], {**after[3], "status": "error", "passed": None}]
    assert "INCOMPLETE: 3 of 4" in report.compare(two, before, two, broken)
    with pytest.raises(SystemExit, match="same tasks"):
        report.compare(CONFIG, before, CONFIG, after[:2])


@pytest.mark.parametrize("small, large, answer", [
    ([1] * 40, [1] * 40, "yes"),
    ([0] * 40, [1] * 40, "no"),
    ([1, 0] * 20, [1, 1] * 20, "no"),
    ([1] * 34 + [0] * 6, [1] * 38 + [0] * 2, "can't tell"),
])
def test_the_main_question_gets_an_answer(small, large, answer):
    def side(model, passed, **other):
        runs = [fake(f"t{i:02}", 0, bool(p)) for i, p in enumerate(passed)]
        config = {"model": model, "layers": [], "tasks": [r["task"] for r in runs], "trials": 1, "split": "holdout", "fingerprint": "a"}
        return {**config, **other}, runs

    assert f"**Answer: {answer}.**" in report.compare(*side("large", large), *side("small", small))
    assert "Answer" not in report.compare(*side("small", large), *side("small", small))  # the same model twice
    config, runs = side("small", small)
    assert "Answer" not in report.compare(*side("large", large), {**config, "trials": 2}, runs)  # not finished yet
    assert "Answer" not in report.compare(*side("large", large, split="dev"), *side("small", small, split="dev"))
    with pytest.raises(SystemExit, match="same code"):
        report.compare(*side("large", large), *side("small", small, fingerprint="b"))


def test_a_report_without_completed_runs_says_so():
    for runs in ([], [fake("a", 0, None, status="error")]):
        assert "No completed runs" in report.render(CONFIG, runs)


def test_a_run_can_be_read_step_by_step(tmp_path):
    benchmark.run_all(tmp_path, CONFIG, Recorded(reply(text="Email?"), GOOD), [MISSING], 1)
    text = report.show(json.loads((tmp_path / f"{MISSING.id}-0.json").read_text()))
    for part in ["PASSED", MISSING.customer, "Email?", MISSING.reply, "refund_order", '"ok": true']:
        assert part in text
