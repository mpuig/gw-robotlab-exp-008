"""Audit the exported matrix with the Python standard library only."""

from collections import Counter
from itertools import product
import json
from pathlib import Path
from statistics import median

CASES = "control request_lost reply_lost unfinished miss miss_silent prior_miss absent stale false_positive late_sensor slip masked uncertain_miss".split()


def require(ok, context):
    if not ok:
        raise ValueError(context)


def validate(rows):
    keys = [(r["case"], r["mode"], r["period"]) for r in rows]
    require(Counter(keys) == Counter(product(CASES, "ABCD", [10, 20, 50])), "inventory")
    for r in rows:
        case, mode, period = r["case"], r["mode"], r["period"]

        def scan(t):
            return (t + period - 1) // period * period

        missing = case == "request_lost"
        pending = case in ("unfinished", "prior_miss", "uncertain_miss")
        timeout = missing or pending or case in ("reply_lost", "miss_silent", "slip")
        retry = missing or (timeout and mode == "A")
        history = r["actions"]
        require(r["prior"] == int(case == "prior_miss"), r)
        if timeout:
            require(
                history[0]["ms"] == 8100
                and history[0]["response"] == 2
                and history[0]["act"] == (1 if mode == "A" else 2),
                r,
            )
        if timeout and mode != "A":
            require(
                history[1]["ms"] == scan(8124)
                and history[1]["response"] == (3 if missing else 4 if pending else 5),
                r,
            )
            require(not missing or history[1]["act"] == 1, r)
        require(len(history) == 1 + int(timeout and mode != "A") + int(retry), r)
        end = history[-1]
        expected_time = 8400 * int(retry) + (
            scan(8012) if retry or not timeout else scan(8124)
        )
        require(end["ms"] == r["ms"] == expected_time, r)
        for e in history:
            offset = 8400 if e["ms"] > 8400 else 0
            latency = 52 if not offset and case == "late_sensor" else 12
            capture = offset + 6 + 40 * ((e["ms"] - offset - latency - 6) // 40)
            if not offset and case == "stale":
                capture = min(7846, capture)
            if not offset and case == "absent":
                capture = None
            require(
                capture == e["capture"]
                and e["fresh"] == (capture is not None and e["ms"] - capture <= 60),
                r,
            )
        occupied = end["mask"] in (1, 2)
        if mode == "D":
            close = end["fresh"] and (
                (not r["prior"] and occupied) or (r["prior"] == 1 and end["mask"] == 3)
            )
        elif pending and not retry:
            close = mode == "C" and end["fresh"] and occupied
        else:
            close = True
        require(r["close"] == bool(close) and end["act"] == (3 if close else 4), r)
        require(
            set(r["parts"]) <= {0, 1} and len(set(r["parts"])) == len(r["parts"]), r
        )
        require(r["new"] == len(r["parts"]) - r["prior"], r)


def summary(rows):
    for period, mode in product((20, 10, 50), "ABCD"):
        group = [r for r in rows if r["period"] == period and r["mode"] == mode]
        counts = Counter(r["new"] for r in group)
        ok = sum(r["close"] and r["new"] == 1 for r in group)
        wrong = sum(r["close"] and r["new"] != 1 for r in group)
        holds = counts[1] - ok
        recovery = [r["ms"] - 8100 for r in group if r["actions"][0]["response"] == 2]
        print(
            period,
            mode,
            "0/1/2",
            *(counts[i] for i in range(3)),
            "correct/wrong/help/withheld",
            ok,
            wrong,
            len(group) - ok - wrong,
            holds,
            "rate",
            round(ok * 3600 / (len(group) * 16.8), 1),
            "timeout min/median/max",
            min(recovery),
            median(recovery),
            max(recovery),
        )


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "evidence/matrix.jsonl"
    data = [json.loads(line) for line in path.read_text().splitlines()]
    validate(data)
    summary(data)
