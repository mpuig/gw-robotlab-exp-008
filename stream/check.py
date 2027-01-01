"""Compare a rerun with first-run evidence, excluding PIDs and host timing."""

import json
from pathlib import Path
import sys


def normalized(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for row in rows:
        events = row["events"]
        pids = [e["pid"] for e in events if e["event"] == "start"]
        if len(set(pids)) != len(pids):
            raise ValueError("replacement PID was reused")
        for e in events:
            if "pid" in e:
                e["pid"] = pids.index(e["pid"])
            if e["event"] == "delay" and e.pop("elapsed_ms") < 149:
                raise ValueError("missing delay")
    return rows


if __name__ == "__main__":
    actual = normalized(Path(sys.argv[1]))
    if actual != normalized(Path(__file__).with_name("traces.jsonl")):
        raise SystemExit("trace mismatch")
    for policy in ("naive", "durable"):
        rows = [r for r in actual if r["policy"] == policy]
        totals = {
            field: sum(r[field] for r in rows) for field in ("invalid", "help", "extra")
        }
        totals["credits"] = sum(len(r["credits"]) for r in rows)
        totals["duplicates"] = sum(r["late"] == "duplicate" for r in rows)
        totals["misassigned"] = sum(r["arrivals"] != {"0": "A", "1": "B"} for r in rows)
        print(policy, totals)
