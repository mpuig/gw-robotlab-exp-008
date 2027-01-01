"""Drive a real OPC UA session against a disposable order server."""

import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import signal
import sys
import tempfile

from asyncua import Client, ua
from cell import Cell, Judge, OUTPUTS
from process_pilot import reconcile
from transport.server import URI


@asynccontextmanager
async def session(db, fault):
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-B",
        "-m",
        "transport.server",
        str(db),
        fault,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        port = int(await asyncio.wait_for(process.stdout.readline(), 15))
        async with Client(f"opc.tcp://127.0.0.1:{port}/bench/", timeout=4) as client:
            ns = await client.get_namespace_index(URI)
            worker = client.get_node(ua.NodeId("Worker", ns))

            async def request(method, key="P001"):
                (status,) = await worker.call_method(ua.NodeId(method, ns), key)
                return status

            yield request, process
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 6)
            except TimeoutError:
                process.kill()
                await process.wait()
                raise


def require(condition):
    if not condition:
        raise RuntimeError("Unexpected transport or plant outcome")


async def trial(db, fault, miss):
    cell = Cell()
    judge = Judge(cell.m)
    before = cell.beams(OUTPUTS, 0.12)
    async with session(db, fault) as (call, child):
        require(await call("Lookup") == "absent")
        require(await call("Submit") == "dispatch")
        require(await call("Lookup") == "accepted")
        await asyncio.to_thread(cell.advance, judge, True, miss)
        try:
            reply = await call("Finish")
        except (ConnectionError, TimeoutError, ua.UaError):
            require(
                fault != "control"
                and await asyncio.wait_for(child.wait(), 5) == -signal.SIGKILL
            )
            reply = None
        else:
            require(fault == "control" and reply == "recorded")
    # Reconnect on a new server process even in controls to check persistence.
    async with session(db, "control") as (call, _):
        state = await call("Lookup")
        duplicate = await call("Submit")
        require(
            duplicate == "duplicate" and await call("Lookup", "unrelated") == "absent"
        )
        require(state == ("accepted" if fault == "before_commit" else "motion_done"))
    now = cell.tick * 2
    reading = cell.beams(OUTPUTS, 0.12)
    decision = reconcile(before, (now, reading), now)
    await asyncio.to_thread(cell.advance, judge)
    parts = judge.verified(cell.tick)
    require(parts == ([] if miss else [0]))
    require(decision == ("help" if miss else "close"))
    return dict(
        fault=fault,
        miss=miss,
        finish_reply=reply,
        journal=state,
        resubmit=duplicate,
        read_ms=now,
        beams=reading,
        decision=decision,
        verified_parts=parts,
    )


async def main():
    for fault in ("control", "before_commit", "after_commit"):
        for miss in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                result = await trial(Path(folder) / "worker.db", fault, miss)
                print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
