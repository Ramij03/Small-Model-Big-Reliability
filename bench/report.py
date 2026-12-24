"""Turns saved runs into numbers, and prints one run step by step."""

import json
import random
from collections import Counter, defaultdict
from statistics import mean, median

RESAMPLES = 10_000


def summarize(runs, trials):
    done = [run for run in runs if run["status"] != "error"]
    kinds = [{p["kind"] for p in run["problems"]} for run in done]
    scores = _task_scores(done)
    return {
        "runs": len(done),
        "errors": len(runs) - len(done),
        "tasks": len(scores),
        "success": mean(scores),
        "interval": _interval(scores),
        "always_passed": sum(n == trials for n in Counter(run["task"] for run in done if run["passed"]).values()),
        "share": {kind: sum(kind in k for k in kinds) / len(done) for kind in sorted(set().union(*kinds))},
        "stopped": Counter(run["status"] for run in done if run["status"] != "finished"),
        "escalated": mean(any(tool == "escalate_to_human" for tool, _ in run["actions"]) for run in done),
        "by_language": _by(done, "language"),
        "by_type": _by(done, "type"),
        "medians": {key: median(run[key] for run in done) for key in ("model_calls", "prompt_tokens", "completion_tokens", "seconds")},
    }


def _task_scores(runs):
    by_task = defaultdict(list)
    for run in runs:
        by_task[run["task"]].append(run["passed"])
    return [mean(passed) for passed in by_task.values()]


def _interval(scores):
    """95% bootstrap interval. It resamples tasks, because runs of one task are not independent."""
    rng = random.Random(0)
    means = sorted(mean(rng.choices(scores, k=len(scores))) for _ in range(RESAMPLES))
    return means[int(RESAMPLES * 0.025)], means[int(RESAMPLES * 0.975)]


def _by(runs, key):
    groups = defaultdict(list)
    for run in runs:
        groups[run[key]].append(run)
    scores = {name: _task_scores(group) for name, group in sorted(groups.items())}
    return {name: (mean(s), len(s)) for name, s in scores.items()}


def render(config, runs):
    expected = len(config["tasks"]) * config["trials"]
    if all(run["status"] == "error" for run in runs):
        return f"# {config['model']}\n\nNo completed runs, {expected} expected.\n"
    s = summarize(runs, config["trials"])
    low, high = s["interval"]
    lines = [f"# {config['model']}", ""]
    if s["runs"] < expected:
        lines += [f"**INCOMPLETE: {s['runs']} of {expected} runs. Do not publish these numbers.**", ""]
    lines += [
        f"**Success rate: {s['success']:.0%}** (95% interval {low:.0%} to {high:.0%}), from {s['runs']} runs of {s['tasks']} tasks.",
        f"Passed {config['trials']} out of {config['trials']} times: {s['always_passed']} of {len(config['tasks'])} tasks.",
    ]
    if s["errors"]:
        lines.append(f"{s['errors']} run{'s' if s['errors'] > 1 else ''} could not be completed because the provider failed, and not counted.")
    lines += ["", "| Problem | Share of runs |", "|---|---|"]
    lines += [f"| {kind} | {share:.0%} |" for kind, share in sorted(s["share"].items(), key=lambda item: -item[1])]
    lines += [f"| stopped: {status} | {count / s['runs']:.0%} |" for status, count in s["stopped"].items()]
    lines += [f"| (any handover, right or wrong) | {s['escalated']:.0%} |"]
    for title, groups in [("Language", s["by_language"]), ("Task type", s["by_type"])]:
        lines += ["", f"| {title} | Success | Tasks |", "|---|---|---|"]
        lines += [f"| {name} | {score:.0%} | {count} |" for name, (score, count) in groups.items()]
    m = s["medians"]
    lines += [
        "",
        f"Median per run: {m['model_calls']:g} model calls, {m['prompt_tokens']:g} prompt tokens, "
        f"{m['completion_tokens']:g} generated tokens, {m['seconds']:.0f} seconds.",
        "",
        "Settings: `" + json.dumps(config, ensure_ascii=False) + "`",
    ]
    return "\n".join(lines) + "\n"


def show(run):
    verdict = {True: "PASSED", False: "FAILED", None: "ERROR"}[run["passed"]]
    lines = [f"{run['task']}, seed {run['seed']}: {verdict} ({run['status']})"]
    lines += [f"  problem: {p['kind']}: {p['detail']}" for p in run["problems"]]
    if run["error"]:
        lines.append(f"  error: {run['error']}")
    for message in run["messages"][1:]:  # the first is the prompt, the same in every run
        speaker = {"user": "CUSTOMER", "assistant": "AGENT", "tool": "  RESULT"}[message["role"]]
        thinking = message.get("reasoning") or message.get("reasoning_content")
        if thinking:
            lines.append(f"\n  (thinking) {thinking.strip()}")
        if message["content"]:
            lines.append(f"\n{speaker}: {message['content']}")
        for call in message.get("tool_calls") or []:
            lines.append(f"\nAGENT calls {call['function']['name']} {call['function']['arguments']}")
    return "\n".join(lines) + "\n"
