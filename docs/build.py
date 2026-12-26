"""Builds docs/data.js, which the demo page shows, from the saved runs of the hidden test.

  uv run python -m docs.build

Every hidden case is included, so nothing is picked by hand. The model's thinking and the facts that layer 4 repeats
are left out to keep the page small. The full records are in results/.
"""

import json
from pathlib import Path

from bench import benchmark, report, tasks

RESULTS = Path("results")
LADDER = ("baseline", "layers-1", "layers-1-3", "layers-1-3-4", "layers-1-3-4-5", "layers-1-3-4-5-6", "layers-all")
PAGE_DATA = Path(__file__).parent / "data.js"


def steps(run):
    """The conversation as the page shows it: what was said, and each tool call with its result."""
    shown, calls, blocked = [], [], list(run["blocked"])
    for message in run["messages"][1:]:  # the first is the prompt, the same in every run
        if message["role"] == "tool":
            call, result = calls.pop(0), json.loads(message["content"])
            result.pop("known_facts", None)
            step = {"tool": call["name"], "inputs": call["arguments"], "result": result}
            if not result["ok"] and blocked and result["error"].startswith(blocked[0]["error"]):
                step["layer"] = blocked.pop(0)["layer"]
            shown.append(step)
            continue
        if message["content"]:
            shown.append({"who": "customer" if message["role"] == "user" else "agent", "text": message["content"]})
        calls += [call["function"] for call in message.get("tool_calls") or []]
    assert not blocked, f"{run['task']}: a blocked call was not found in the conversation"
    return shown


def ladder():
    """Milestone 4: the layers added one at a time, on 14 practice tasks tried 5 times each."""
    rungs = []
    for name in LADDER:
        runs = benchmark.load(RESULTS / name)
        kinds = [{problem["kind"] for problem in run["problems"]} for run in runs]
        counts = {kind: sum(kind in found for found in kinds) for kind in ("wrong_escalation", "missing_action", "policy")}
        rungs.append({"layers": benchmark.load_config(RESULTS / name)["layers"], "runs": len(runs), "passed": sum(run["passed"] for run in runs), **counts})
    return rungs


def build(none="holdout-none", all_="holdout-all", large="holdout-large", split="holdout"):
    runs = {name: benchmark.load(RESULTS / name) for name in (none, all_, large)}
    by_task = {name: {run["task"]: run for run in found} for name, found in runs.items()}
    scores = {}
    for key, name in (("none", none), ("all", all_), ("large", large)):
        summary = report.summarize(runs[name], 1)
        scores[key] = {"success": summary["success"], "interval": summary["interval"], "passed": sum(run["passed"] for run in runs[name])}
    cases = []
    for task in tasks.load(split):
        case = {"id": task.id, "type": task.type, "language": task.language, "brief": task.brief}
        case["large"] = by_task[large][task.id]["passed"]
        for key, name in (("none", none), ("all", all_)):
            run = by_task[name][task.id]
            case[key] = {
                "passed": run["passed"],
                "status": run["status"],
                "problems": [[problem["kind"], problem["detail"]] for problem in run["problems"]],
                "seconds": round(run["seconds"]),
                "steps": steps(run),
            }
        cases.append(case)
    gaps = [case["all"]["passed"] - case["large"] for case in cases]
    low, high = report._interval(gaps)
    gap = {"points": sum(gaps) / len(gaps), "interval": [low, high], "answer": report._answer(low, high)}
    return {"scores": scores, "gap": gap, "ladder": ladder(), "cases": cases}


def text(data):
    # "</" would end the script early if a message ever held "</script>"
    return "const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n"


if __name__ == "__main__":
    PAGE_DATA.write_text(text(build()), encoding="utf-8")
    print(f"{PAGE_DATA}: {PAGE_DATA.stat().st_size / 1e6:.1f} MB")
