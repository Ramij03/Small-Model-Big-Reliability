"""Run the benchmark. Settings come from the environment, see .env.example.

  uv run --env-file .env python -m bench run baseline --trials 5
  uv run python -m bench report baseline
  uv run python -m bench show baseline refuse-day-31 0
  uv run python -m bench compare baseline layers-1
"""

import argparse
import json
import os
import urllib.request
from pathlib import Path

from bench import benchmark, report
from bench.client import Client
from bench.layers import AVAILABLE


def ollama_version(base_url, model):
    """Record exactly which model file and Ollama version ran. Other providers return nothing."""
    root = base_url.removesuffix("/").removesuffix("/v1")
    try:
        with urllib.request.urlopen(f"{root}/api/version", timeout=5) as response:
            version = json.load(response)["version"]
        with urllib.request.urlopen(f"{root}/api/tags", timeout=5) as response:
            digests = {m["name"]: m["digest"] for m in json.load(response)["models"]}
    except (OSError, ValueError, KeyError):
        return {}
    return {"ollama": version, "digest": digests.get(model, digests.get(f"{model}:latest"))}


def parse_layers(text):
    chosen = sorted({int(number) for number in text.split(",")})
    if set(chosen) - set(AVAILABLE):
        raise argparse.ArgumentTypeError(f"choose from {', '.join(map(str, AVAILABLE))}")
    return chosen


def main():
    parser = argparse.ArgumentParser(prog="bench", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("results"))
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("name")
    run.add_argument("--trials", type=int, default=5)
    run.add_argument("--split", choices=["dev", "holdout"], default="dev")
    run.add_argument("--task", action="append", help="run only this task; can be repeated")
    run.add_argument("--final", action="store_true", help="allow the one holdout run")
    run.add_argument("--layers", type=parse_layers, default=[], help="for example 1,3")
    compare = commands.add_parser("compare")
    compare.add_argument("before")
    compare.add_argument("after")
    commands.add_parser("report").add_argument("name")
    show = commands.add_parser("show")
    show.add_argument("name")
    show.add_argument("task")
    show.add_argument("seed", type=int)
    options = parser.parse_args()
    if options.command == "compare":
        folders = [options.out / options.before, options.out / options.after]
        print(report.compare(*(part for folder in folders for part in (benchmark.load_config(folder), benchmark.load(folder)))))
        return
    folder = options.out / options.name

    if options.command == "run":
        chosen = benchmark.choose_tasks(options.split, options.task, options.final)
        settings = json.loads(os.environ.get("MODEL_SETTINGS", "{}"))
        base_url, name = os.environ["MODEL_BASE_URL"], os.environ["MODEL_NAME"]
        if "?" in base_url or "@" in base_url:
            raise SystemExit("MODEL_BASE_URL is saved with the results. Put the key in MODEL_API_KEY instead.")
        stall = int(os.environ.get("MODEL_STALL_SECONDS") or 0) or None
        config = {
            "model": name,
            "base_url": base_url,
            "settings": settings,
            **({"stall_seconds": stall} if stall else {}),
            "hardware": os.environ.get("HARDWARE", "not stated"),
            "provider": ollama_version(base_url, name),
            "split": options.split,
            "tasks": [task.id for task in chosen],
            "trials": options.trials,
            "layers": options.layers,
            "fingerprint": benchmark.fingerprint(options.split),
        }
        client = Client(base_url, name, os.environ.get("MODEL_API_KEY", ""), settings, stall)
        benchmark.run_all(folder, config, client, chosen, options.trials)
    elif options.command == "report":
        text = report.render(benchmark.load_config(folder), benchmark.load(folder))
        (folder / "report.md").write_text(text, encoding="utf-8")
        print(text)
    else:
        print(report.show(json.loads((folder / f"{options.task}-{options.seed}.json").read_text(encoding="utf-8"))))


if __name__ == "__main__":
    main()
