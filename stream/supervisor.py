"""UA client. No simulator or evaluator dependencies."""

import asyncio
import json
import sqlite3
import sys
from contextlib import closing

from asyncua import Client, ua

URI = "urn:gravityworks:exp008:stream"


def gained_one(before, after):
    return sorted(int(y) - int(x) for x, y in zip(before, after, strict=True)) == [0, 1]


async def decide(db, policy, key, call):
    durable = policy == "durable"
    row = db.execute("SELECT state, baseline FROM orders WHERE id=?", (key,)).fetchone()
    if row and row[0] != "pending":
        return "duplicate"
    if row:
        baseline = json.loads(row[1])
        ticket = await call("lookup", key)
        if ticket is None:
            return "help"
    else:
        if durable:
            baseline = await call("beams", key)
            db.execute(
                "INSERT INTO orders VALUES (?, 'pending', ?)",
                (key, json.dumps(baseline)),
            )
        ticket = await call("submit", key)

    result = "help"
    if ticket is not None:
        for _ in range(2 if durable else 1):
            reply = await call("status", key, ticket=ticket)
            if durable and (reply["id"], reply["ticket"]) != (key, ticket):
                continue
            if reply["done"] and (not durable or gained_one(baseline, reply["beams"])):
                result = "close"
            break
    if durable:
        db.execute("UPDATE orders SET state=? WHERE id=?", (result, key))
    elif result == "close":
        db.execute("DELETE FROM orders")
        db.execute("INSERT INTO orders VALUES (?, 'close', NULL)", (key,))
    return result


async def run(url, policy, path):
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, state TEXT, baseline TEXT)"
        )
        async with Client(url, timeout=6) as client:
            ns = await client.get_namespace_index(URI)
            plant = client.get_node(ua.NodeId("Plant", ns))

            async def call(op, key=None, **fields):
                request = json.dumps(dict(op=op, id=key, **fields))
                (reply,) = await plant.call_method(ua.NodeId("Exchange", ns), request)
                return json.loads(reply)

            while (key := await call("next")) is not None:
                result = await decide(db, policy, key, call)
                await call("report", key, result=result)


if __name__ == "__main__":
    asyncio.run(run(*sys.argv[1:]))
