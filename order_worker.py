"""One order worker. No simulator, sensor or evaluator access."""

import json
import sqlite3
import sys


def serve(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, state TEXT NOT NULL)"
    )
    for line in sys.stdin:
        op, key = json.loads(line)
        if op == "submit":
            inserted = db.execute(
                "INSERT OR IGNORE INTO orders VALUES (?, 'accepted')", (key,)
            ).rowcount
            result = "dispatch" if inserted else "duplicate"
        elif op == "lookup":
            row = db.execute("SELECT state FROM orders WHERE id=?", (key,)).fetchone()
            result = row[0] if row else None
        elif op == "prepare_done":
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                "UPDATE orders SET state='motion_done' WHERE id=? AND state='accepted'",
                (key,),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Completion without pending acceptance")
            result = "uncommitted"
        elif op == "commit":
            db.execute("COMMIT")
            result = "committed"
        else:
            raise ValueError(op)
        print(json.dumps(result), flush=True)
    db.close()


if __name__ == "__main__":
    serve(sys.argv[1])
