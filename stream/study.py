"""Surviving plant, fault harness and independent scoring. Run from repo root."""

import asyncio
import json
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
from contextlib import closing

from asyncua import Server, ua, uamethod

from cell import Cell, Judge, INPUTS, OUTPUTS, PARTS
from stream.supervisor import URI

CASES = ("control", "A-before", "A-after", "B-before", "B-after", "delay", "stale")
QUEUE = ("A", "B", "A")
ASSIGNED = {"A": 0, "B": 1}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class Score:
    def __init__(self):
        self.arrivals = {}
        self.credits = {}

    def record(self, key, before, after):
        for part in set(after) - set(before):
            self.arrivals.setdefault(part, key)

    def close(self, key, verified):
        part = ASSIGNED[key]
        if (
            key not in self.credits
            and part not in self.credits.values()
            and part in verified
            and self.arrivals.get(part) == key
        ):
            self.credits[key] = part
            return True
        return False


class Stream:
    def __init__(self, case):
        self.case = case
        self.cell = Cell()
        self.judge = Judge(self.cell.m)
        self.score = Score()
        self.index = 0
        self.replies = {}
        self.pending = None
        self.events = []
        self.killed = False
        self.delayed = False

    def log(self, event, **fields):
        self.events.append(dict(tick=self.cell.tick, event=event, **fields))

    def verified(self):
        return self.judge.verified(self.cell.tick)

    def beams(self):
        return self.cell.beams(OUTPUTS, 0.12)

    def checkpoint(self, tick):
        key, ticket = self.pending
        phase = {2000: "before", 2200: "after"}.get(tick)
        if not phase or self.killed or self.case != f"{key}-{phase}":
            return
        cell = self.cell
        part = PARTS[self.slot]
        contacts = set()
        for pair in cell.d.contact.geom:
            names = {cell.m.geom(i).name for i in pair}
            if part in names:
                contacts.update(names - {part})
        z = float(cell.d.geom_xpos[cell.m.geom(part).id, 2])
        held = {"left", "right"} <= contacts and z > 0.08
        landed = contacts == {"floor"} and z < 0.03
        require(held if phase == "before" else landed, "wrong physical kill boundary")
        self.child.kill()
        code = self.child.wait(timeout=5)
        require(code == -signal.SIGKILL, "supervisor survived")
        self.killed = True
        self.log(
            "kill",
            id=key,
            ticket=ticket,
            pid=self.child.pid,
            code=code,
            motion_tick=tick,
            part=part,
            contacts=sorted(contacts),
            z=z,
        )

    def drain(self):
        key, ticket = self.pending
        prior = self.verified()
        self.cell.advance(self.judge, attempt=True, checkpoint=self.checkpoint)
        after = self.verified()
        self.score.record(key, prior, after)
        self.log("motion", id=key, ticket=ticket, prior=prior, verified=after)
        self.replies[ticket] = dict(
            id=key, ticket=ticket, done=True, beams=self.beams()
        )
        self.pending = None

    async def exchange(self, op, id, **fields):
        key = QUEUE[self.index] if self.index < len(QUEUE) else None
        if op == "next":
            self.log("offer", id=key)
            return key
        require(id == key and key is not None, "queue mismatch")
        if op == "beams":
            return self.beams()
        if op == "lookup":
            ticket = next((t for t, r in self.replies.items() if r["id"] == key), None)
            self.log("lookup", id=key, ticket=ticket)
            return ticket
        if op == "submit":
            require(self.pending is None, "overlapping motions")
            inputs = self.cell.beams(INPUTS, -0.12)
            ticket = None
            if any(inputs):
                self.slot = inputs.index(True)
                ticket = len(self.replies) + 1
                self.pending = key, ticket
            self.log("submit", id=key, ticket=ticket)
            return ticket
        if op == "status":
            ticket = fields["ticket"]
            stale = False
            if key == "B" and not self.delayed and self.case in ("stale", "delay"):
                start = time.monotonic()
                await asyncio.sleep(0.150)
                self.log(
                    "delay", elapsed_ms=round((time.monotonic() - start) * 1000, 2)
                )
                self.delayed = True
                stale = self.case == "stale"
            if self.pending and not stale:
                self.drain()
            reply = self.replies[1 if stale else ticket]
            self.log("status_generated", id=key, ticket=ticket, reply=reply)
            return reply
        require(op == "report", "unknown operation")
        result = fields["result"]
        verified = self.verified()
        valid = self.score.close(key, verified) if result == "close" else None
        self.log("report", id=key, result=result, verified=verified, valid=valid)
        if self.pending:
            self.drain()
        self.index += 1
        return "ack"

    async def run(self, url, policy, path):
        for generation in range(2):
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "stream.supervisor",
                url,
                policy,
                str(path),
            ]
            self.child = subprocess.Popen(cmd)
            self.log("start", pid=self.child.pid, generation=generation)
            try:
                while self.child.poll() is None:
                    await asyncio.sleep(0.01)
            finally:
                if self.child.poll() is None:
                    self.child.kill()
                    self.child.wait()
            if self.child.returncode == 0:
                break
            require(self.killed and generation == 0, "unexpected supervisor failure")
            with closing(sqlite3.connect(path)) as db:
                rows = db.execute("SELECT * FROM orders ORDER BY id").fetchall()
                self.log("restart_snapshot", rows=rows)
        require(
            self.index == len(QUEUE) and self.verified() == [0, 1], "incomplete stream"
        )
        require(self.killed == ("-" in self.case), "incorrect kill count")
        require(self.delayed == (self.case in ("delay", "stale")), "missing delay")
        reports = [e for e in self.events if e["event"] == "report"]
        return dict(
            case=self.case,
            policy=policy,
            events=self.events,
            credits=self.score.credits,
            arrivals=self.score.arrivals,
            invalid=sum(e["valid"] is False for e in reports),
            help=sum(e["result"] == "help" for e in reports),
            extra=sum(e["event"] == "submit" for e in self.events) - 2,
            late=reports[-1]["result"],
        )


async def main(folder):
    require(
        folder.parent == Path("runs") and folder.name.startswith("stream-"),
        "use runs/stream-NAME",
    )
    folder.mkdir()
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://127.0.0.1:0/stream/")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    server.set_identity_tokens([ua.AnonymousIdentityToken])
    ns = await server.register_namespace(URI)
    plant = await server.nodes.objects.add_object_with_id(
        ua.NodeId("Plant", ns), ua.QualifiedName("Plant", ns)
    )

    @uamethod
    async def exchange(parent, request):
        return json.dumps(await trial.exchange(**json.loads(request)))

    string = ua.Argument.scalar(ua.NodeIds.String)
    await plant.add_method_with_id(
        ua.NodeId("Exchange", ns),
        ua.QualifiedName("Exchange", ns),
        exchange,
        [string],
        [string],
    )
    async with server:
        url = f"opc.tcp://127.0.0.1:{server.bserver.port}/stream/"
        with (folder / "traces.jsonl").open("x") as out:
            for case in CASES:
                for policy in ("naive", "durable"):
                    trial = Stream(case)
                    path = folder / f"{case}-{policy}.sqlite"
                    result = await asyncio.wait_for(trial.run(url, policy, path), 20)
                    print(json.dumps(result, sort_keys=True), file=out, flush=True)
                    print(case, policy, result["credits"], result["late"], flush=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
