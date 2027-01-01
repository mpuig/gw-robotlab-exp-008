"""Loopback development server. Fault mode is local startup configuration only."""

import asyncio
import os
import signal
import sqlite3
import sys
from asyncua import Server, ua, uamethod

URI = "urn:gravityworks:exp008:bench"


async def run(path, fault):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, state TEXT NOT NULL)"
    )
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://127.0.0.1:0/bench/")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    server.set_identity_tokens([ua.AnonymousIdentityToken])
    ns = await server.register_namespace(URI)
    cell = await server.nodes.objects.add_object_with_id(
        ua.NodeId("Worker", ns), ua.QualifiedName("Worker", ns)
    )

    @uamethod
    async def submit(parent, key):
        inserted = db.execute(
            "INSERT OR IGNORE INTO orders VALUES (?, 'accepted')", (key,)
        ).rowcount
        return "dispatch" if inserted else "duplicate"

    @uamethod
    async def lookup(parent, key):
        row = db.execute("SELECT state FROM orders WHERE id=?", (key,)).fetchone()
        return row[0] if row else "absent"

    @uamethod
    async def finish(parent, key):
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute(
            "UPDATE orders SET state='motion_done' WHERE id=? AND state='accepted'",
            (key,),
        ).rowcount
        if not changed:
            db.rollback()
            return "not_pending"
        if fault == "before_commit":
            os.kill(os.getpid(), signal.SIGKILL)
        db.commit()
        if fault == "after_commit":
            os.kill(os.getpid(), signal.SIGKILL)
        return "recorded"

    for name, fn in [("Submit", submit), ("Lookup", lookup), ("Finish", finish)]:
        await cell.add_method_with_id(
            ua.NodeId(name, ns),
            ua.QualifiedName(name, ns),
            fn,
            [ua.Argument.scalar(ua.NodeIds.String)],
            [ua.Argument.scalar(ua.NodeIds.String)],
        )
    stop = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
    async with server:
        print(server.bserver.port, flush=True)
        await stop.wait()
    db.close()


if __name__ == "__main__":
    asyncio.run(run(*sys.argv[1:]))
