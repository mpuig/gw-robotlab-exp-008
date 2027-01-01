"""Validate both matrices, then require an exact, bounded set of changes."""

from copy import deepcopy
from itertools import product
import json
from pathlib import Path

from formal.check import require, summary, validate

ROOT = Path(__file__).resolve().parents[1]
CASES = ("miss_silent", "prior_miss", "uncertain_miss")


def load(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    validate(rows)
    return {(r["case"], r["mode"], r["period"]): r for r in rows}


def main():
    old = load(ROOT / "evidence/matrix.jsonl")
    new = load(ROOT / "correction/matrix.jsonl")
    require(old.keys() == new.keys(), "inventory mismatch")
    changes = {k for k in old if old[k] != new[k]}
    require(changes == set(product(CASES, "A", (10, 20, 50))), changes)
    for key in sorted(changes):
        expected = deepcopy(old[key])
        prior = int(key[0] == "prior_miss")
        require(expected["parts"] == list(range(prior)) and expected["new"] == 0, key)
        require(expected["actions"][-1]["mask"] == prior, key)
        expected["parts"].append(prior)
        expected["new"] = 1
        expected["actions"][-1]["mask"] = (1 << (prior + 1)) - 1
        require(new[key] == expected, key)
    print(
        f"{len(changes)} changed rows; {len(new) - len(changes)} identical. No action or time changes."
    )
    summary(list(new.values()))


if __name__ == "__main__":
    main()
