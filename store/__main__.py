"""Try the store by hand:

  python -m store reset
  python -m store find_order '{"order_id": "#W7678072", "email": "noah.brown7922@example.com"}'
  python -m store log
"""

import argparse
import json
from pathlib import Path

from store import seed
from store.tools import TOOLS, call


def main():
    parser = argparse.ArgumentParser(prog="store", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--db", type=Path, default=Path("out/store.db"))
    parser.add_argument("command", choices=["reset", "log", *TOOLS])
    parser.add_argument("inputs", nargs="?", default="{}", help="tool inputs as JSON")
    options = parser.parse_args()
    try:
        inputs = json.loads(options.inputs)
    except (ValueError, RecursionError) as error:
        parser.error(f"inputs are not valid JSON: {error}")

    options.db.parent.mkdir(parents=True, exist_ok=True)
    conn = seed.connect(options.db)
    is_empty = conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    if options.command == "reset" or is_empty:
        # Build in memory, then copy in one step, so a failure never leaves half a store.
        seed.build().backup(conn)

    if options.command == "reset":
        print(f"Fresh store in {options.db}")
    elif options.command == "log":
        for number, tool, args, ok, result in conn.execute("SELECT * FROM action_log ORDER BY id"):
            print(number, "ok" if ok else "FAILED", tool, args, result)
    else:
        print(json.dumps(call(conn, options.command, inputs), ensure_ascii=False, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
