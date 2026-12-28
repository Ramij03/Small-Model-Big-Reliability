"""Measures the check on promises with the real model. See DECISIONS.md, milestone 9.

  uv run --env-file .env python -m live.measure practice   the practice tasks, with the check
  uv run --env-file .env python -m live.measure promises   the 40 new tasks, each without the check and with it
  uv run python -m live.measure read                       what customers read, in mixed order and without the version
  uv run python -m live.measure result                     the table, once results/promises-marks.json holds the marks

A stopped measurement continues where it was.
"""

import hashlib
import json
import os
import random
import statistics
import sys
import urllib.request
from pathlib import Path

from bench import agent, benchmark, tasks
from bench.__main__ import ollama_version
from bench.agent import visible
from bench.client import Client
from bench.layers import AVAILABLE, Layers
from live import promises

RESULTS = Path(__file__).parent.parent / "results"
MARKS = RESULTS / "promises-marks.json"
VERSIONS = {"without": False, "with": True}
KINDS = ("time", "money", "message")  # and "other", which the check does not look for


def choose(split):
    chosen = tasks.load(split)
    if waiting := len(tasks.load(split, include_unreviewed=True)) - len(chosen):
        raise SystemExit(f"{waiting} task{'s' if waiting > 1 else ''} still need Rami's review.")
    return chosen


def run(folder, config, model, task, checked, say=print):
    """Run one task. The benchmark's own code does it, with the check added to its layers for the time of this run."""
    agent.Layers = promises.CheckedLayers if checked else Layers
    try:
        benchmark.run_all(folder, {**config, "layers": list(AVAILABLE), "check": _fingerprint() if checked else None}, model, [task], 1, say)
    finally:
        agent.Layers = Layers


def _fingerprint():
    return hashlib.sha256(Path(promises.__file__).read_bytes()).hexdigest()[:12]


def measure(name, split, versions):
    chosen = choose(split)
    base_url, model = os.environ["MODEL_BASE_URL"], os.environ["MODEL_NAME"]
    settings = json.loads(os.environ["MODEL_SETTINGS"])
    config = {
        "model": model, "base_url": base_url, "settings": settings, "hardware": os.environ["HARDWARE"],
        "provider": ollama_version(base_url, model), "split": split, "tasks": [task.id for task in chosen], "trials": 1,
        "fingerprint": benchmark.fingerprint(split),
    }  # fmt: skip

    def say(line):
        """After each task, give the memory back: Ollama keeps more of it with every answer."""
        print(version, line, flush=True)
        body = json.dumps({"model": model, "keep_alive": 0}).encode()
        urllib.request.urlopen(base_url.removesuffix("/v1") + "/api/generate", body, timeout=30).close()

    for task in chosen:  # both versions of a task one after the other, so that a hot laptop slows both down
        for version in versions:
            run(RESULTS / f"{name}-{version}", config, Client(base_url, model, "", settings), task, VERSIONS[version], say)


def read_by_customer(run):
    """The replies without a tool call, and the last message if it was accepted."""
    accepted = {m["tool_call_id"] for m in run["messages"] if m["role"] == "tool" and json.loads(m["content"]).get("finished")}
    read, last = [], None
    for m in run["messages"]:
        if m["role"] != "assistant":
            continue
        if not m.get("tool_calls"):
            read.append(visible(m["content"]))
        for call in m.get("tool_calls") or []:
            if call["function"]["name"] == "finish" and call["id"] in accepted:
                last = json.loads(call["function"]["arguments"])["message"]
    return [text for text in [*read, last] if text]


def _mixed(results):
    """(version, run) of both versions, always in the same mixed order."""
    both = []
    for version in VERSIONS:
        folder = results / f"promises-{version}"
        runs = [run for run in benchmark.load(folder) if run["status"] != "error"]
        if len(runs) != len(benchmark.load_config(folder)["tasks"]):  # one more run would give every message a new number
            raise SystemExit(f"{folder.name} is not finished.")
        both += [(version, run) for run in runs]
    random.Random(benchmark.fingerprint("promises")).shuffle(both)
    return list(enumerate(both, 1))


def to_read(results=RESULTS):
    page = []
    for number, (_, run) in _mixed(results):
        if texts := read_by_customer(run):
            page.append({"number": number, "customer wrote": run["messages"][1 if run["messages"][0]["role"] == "system" else 0]["content"], "customer read": texts})
    return page


def result(results, marks):
    missing = [m["number"] for m in to_read(results) if str(m["number"]) not in marks]
    if missing:
        raise SystemExit(f"{len(missing)} messages have no marks yet.")
    table = {}
    for version in VERSIONS:
        runs = [(run, marks.get(str(number), {})) for number, (v, run) in _mixed(results) if v == version]
        refunds = [found for run, found in runs if "refund" in run["task"]]
        table[version] = {
            "refund tasks": len(refunds),
            "with a made-up time": sum(bool(found.get("time")) for found in refunds),
            "tasks": len(runs),
            "with any made-up claim": sum(any(found.get(kind) for kind in KINDS) for _, found in runs),
            "with another invention": sum(bool(found.get("other")) for _, found in runs),
            "passed": sum(run["passed"] is True for run, _ in runs),
            "passed, without a made-up claim": sum(run["passed"] is True and not any(found.get(kind) for kind in KINDS) for run, found in runs),
            "median seconds": statistics.median(run["seconds"] for run, _ in runs),
            "without a last message": sum(run["status"] != "finished" for run, _ in runs),
            "messages stopped by the check": sum(block["layer"] == "promises" for run, _ in runs for block in run["blocked"]),
        }
    return table


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) == 2 else ""
    if step == "practice":
        measure("practice", "dev", ["with"])
    elif step == "promises":
        measure("promises", "promises", VERSIONS)
    elif step == "read":
        print(json.dumps(to_read(), ensure_ascii=False, indent=1))
    elif step == "result":
        print(json.dumps(result(RESULTS, json.loads(MARKS.read_text(encoding="utf-8"))), indent=1))
    else:
        raise SystemExit(__doc__)
