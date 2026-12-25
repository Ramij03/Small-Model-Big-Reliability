"""Runs tasks many times and saves each run to its own file, so a stopped benchmark can continue."""

import hashlib
import json
from pathlib import Path

from bench import agent, tasks

ROOT = Path(__file__).parent.parent
# A change in any of these makes old and new runs different experiments.
FIXED_FILES = [
    ROOT / "Modelfile",
    *(ROOT / "bench" / f"{name}.py" for name in ("agent", "client", "grader", "layers", "policy", "tasks")),
    *sorted((ROOT / "store").glob("*.*")),
]
MAX_ERRORS_IN_A_ROW = 3


def fingerprint(split):
    files = [*FIXED_FILES, tasks.FOLDER / f"{split}.toml"]
    return hashlib.sha256(b"\0".join(path.read_bytes() for path in files)).hexdigest()[:12]


def choose_tasks(split, only, final):
    if split == "holdout" and not final:
        raise SystemExit("The holdout tasks are run once, at the end of the project. Add --final if this is that run.")
    if split == "holdout" and only:
        raise SystemExit("The holdout runs once, with all of them. Run it without --task.")
    chosen = tasks.load(split)
    waiting = len(tasks.load(split, include_unreviewed=True)) - len(chosen)
    if split == "holdout" and waiting:
        raise SystemExit(f"{waiting} task{'s' if waiting > 1 else ''} still need Rami's review. The holdout runs once, with all of them.")
    unknown = set(only or []) - {task.id for task in chosen}
    if unknown:
        raise SystemExit(f"Unknown tasks: {', '.join(sorted(unknown))}")
    return [task for task in chosen if not only or task.id in only]


def run_all(folder, config, model, chosen, trials, say=print):
    folder.mkdir(parents=True, exist_ok=True)
    saved_config = folder / "config.json"
    if not saved_config.exists():
        _save(saved_config, config)
    elif _read(saved_config) != config:
        raise SystemExit(f"{folder} was made with other settings. Use a new name.")

    errors = 0
    for seed in range(trials):
        for task in chosen:
            path = folder / f"{task.id}-{seed}.json"
            if path.exists() and _read(path)["status"] != "error":
                continue
            run = agent.run(task, model, seed, config["layers"])
            _save(path, run)
            verdict = {True: "PASS ", False: "FAIL ", None: "ERROR"}[run["passed"]]
            reasons = run["error"] or ", ".join(sorted({p["kind"] for p in run["problems"]}))
            say(f"{verdict} {task.id}-{seed} {run['model_calls']} calls {run['seconds']:.0f}s {run['status']} {reasons}")
            errors = errors + 1 if run["error"] else 0
            if errors == MAX_ERRORS_IN_A_ROW:
                raise SystemExit(f"Stopped after {errors} failed requests in a row: {run['error']}")


def load_config(folder):
    return _read(folder / "config.json")


def load(folder):
    runs = [_read(path) for path in folder.glob("*.json") if path.name != "config.json"]
    return sorted(runs, key=lambda run: (run["task"], run["seed"]))


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path, value):
    """Write beside the target, then swap, so a stopped program never leaves half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8", errors="replace")
    temporary.replace(path)
