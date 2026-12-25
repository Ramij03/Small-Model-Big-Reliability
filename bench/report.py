"""Turns saved runs into numbers, and prints one run step by step."""

import json
import random
from collections import Counter, defaultdict
from statistics import mean, median

RESAMPLES = 10_000
MARGIN = 0.10  # "matches the large model" means at most this far below it. Fixed before any run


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
    return "\n".join(lines) + "\n" + _blocked(runs)


def compare(config_before, before, config_after, after):
    """Two versions side by side. The interval resamples tasks and keeps each task's two scores together."""
    sides = [[run for run in runs if run["status"] != "error"] for runs in (before, after)]
    names = sorted({run["task"] for run in sides[0]})
    if names != sorted({run["task"] for run in sides[1]}):
        raise SystemExit("Both versions need the same tasks.")
    two_models = config_before["model"] != config_after["model"]
    if two_models and any(config_before[key] != config_after[key] for key in ("split", "fingerprint")):
        raise SystemExit("Two models can only be compared on the same code and tasks.")
    scores = [_task_scores(sorted(runs, key=lambda run: run["task"])) for runs in sides]
    changes = [b - a for a, b in zip(*scores)]
    low, high = _interval(changes)
    finished = [len(side) for side in sides]
    expected = [len(config["tasks"]) * config["trials"] for config in (config_before, config_after)]
    short = [f"{done} of {all_}" for done, all_ in zip(finished, expected) if done < all_]
    titles = [f"{config['model'] + ', ' if two_models else ''}layers {config['layers'] or 'none'}" for config in (config_before, config_after)]
    final = two_models and config_after["split"] == "holdout"
    lines = [
        *([f"**INCOMPLETE: {', '.join(short)} runs. Do not use these numbers.**", ""] if short else []),
        f"# Before: {titles[0]}. After: {titles[1]}",
        "",
        *([f"**Answer: {_answer(low, high)}.** Is the second at most {MARGIN * 100:.0f} points below the first?", ""] if final and not short else []),
        f"Success: {mean(scores[0]):.0%} before, {mean(scores[1]):.0%} after. "
        f"Change: {mean(changes) * 100:+.0f} points (95% interval {low * 100:+.0f} to {high * 100:+.0f}).",
        "",
        "| Task | Before | After |",
        "|---|---|---|",
    ]
    for name in names:
        passed = [[run["passed"] for run in runs if run["task"] == name] for runs in sides]
        lines.append(f"| {name} | " + " | ".join(f"{sum(p)}/{len(p)}" for p in passed) + " |")
    counts = [Counter(kind for run in runs for kind in {p["kind"] for p in run["problems"]}) for runs in sides]
    lines += ["", "| Problem | Runs before | Runs after |", "|---|---|---|"]
    lines += [f"| {kind} | {counts[0][kind]} | {counts[1][kind]} |" for kind in sorted({*counts[0], *counts[1]})]
    medians = [{key: median(run[key] for run in runs) for key in ("model_calls", "seconds")} for runs in sides]
    lines += [f"| (median model calls) | {medians[0]['model_calls']:g} | {medians[1]['model_calls']:g} |"]
    lines += [f"| (median seconds) | {medians[0]['seconds']:.0f} | {medians[1]['seconds']:.0f} |"]
    return "\n".join(lines) + "\n" + _blocked(sides[1])


def _answer(low, high):
    if low >= -MARGIN:
        return "yes"
    return "no" if high < -MARGIN else "can't tell"


def _blocked(runs):
    """How often each layer stepped in. Without this, its work would look like the model's."""
    counts = Counter(block["layer"] for run in runs for block in run.get("blocked", []))
    if not counts:
        return ""
    lines = ["", "| Layer | Calls it blocked |", "|---|---|"]
    return "\n".join(lines + [f"| {layer} | {count} |" for layer, count in sorted(counts.items())]) + "\n"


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
