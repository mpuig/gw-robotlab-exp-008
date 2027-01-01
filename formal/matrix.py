"""Simulation-clock cyclic controller and application-layer fault scheduler."""

import asyncio
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import time

import rclpy
from rclpy.serialization import serialize_message
from std_msgs.msg import String
from stack.run import Trace
from transport.bench import session, require

CASES = "control request_lost reply_lost unfinished miss miss_silent prior_miss absent stale false_positive late_sensor slip masked uncertain_miss".split()
OUT = Path("/out")


class Record(Trace):
    def log(self, name, kind, **data):
        event = dict(order=name, kind=kind, **data)
        self.events.append(event)
        self.writer.write(
            self.topic,
            serialize_message(String(data=json.dumps(event, sort_keys=True))),
            time.time_ns(),
        )


class Bridge:
    def __init__(self):
        self.node = rclpy.create_node("cyclic_adapter")
        self.pub = self.node.create_publisher(String, "/gw008/command", 10)
        self.replies = []
        self.sub = self.node.create_subscription(
            String, "/gw008/response", self.replies.append, 10
        )
        stop = time.monotonic() + 20
        while (
            not self.pub.get_subscription_count() or not self.sub.get_publisher_count()
        ):
            require(time.monotonic() < stop)
            rclpy.spin_once(self.node, timeout_sec=0.05)

    def run(self, command):
        self.pub.publish(String(data=json.dumps(command)))
        stop = time.monotonic() + 15
        while not self.replies:
            require(time.monotonic() < stop)
            rclpy.spin_once(self.node, timeout_sec=0.1)
        reply = json.loads(self.replies.pop().data)
        require(reply["key"] == command["key"] and reply["slot"] == command["slot"])
        return reply


def readings(samples, case):
    for t, m in samples:
        if case == "absent" or (case == "stale" and t > 7846):
            continue
        if case == "false_positive":
            m |= 1
        if case == "masked":
            m = 0
        yield t + (52 if case == "late_sensor" else 12), t, m


async def trial(plc, ros, call, trace, case, mode, period):
    key = f"{case}-{mode}-{period}"
    plc.reset()
    policy = "ABCD".index(mode) + 1
    require(plc.scan(policy, 0, 0, 0, 0) == 1)
    finished = False
    prior = 0
    decisions = []
    for slot in (1, 2):
        setting = case if slot == 1 else "control"
        offset = (slot - 1) * 8400
        order = key + "-retry" if slot == 2 and mode == "A" else key
        pick = not finished and setting != "request_lost"
        if pick:
            require(await call("Submit", order) == "dispatch")
        command = dict(case=case, key=key, slot=slot, pick=pick, worker_id=order)
        payload = await asyncio.to_thread(ros.run, command)
        trace.log(key, "slot", ms=offset, command=command, observed=payload)
        if slot == 1:
            prior = payload["baseline"]
        recorded = pick and setting not in (
            "unfinished",
            "prior_miss",
            "uncertain_miss",
        )
        if recorded:
            require(await call("Finish", order) == "recorded")
        reply = recorded and setting not in ("reply_lost", "miss_silent", "slip")
        trace.log(key, "motion", ms=offset + 8000, recorded=recorded, reply=reply)
        pending = list(readings(payload["samples"], setting))
        i = 0
        due, status = (8012, 1) if reply else (8100, 2)
        if finished:
            due = 99999
        for t in range(period, 8401, period):
            while i < len(pending) and pending[i][0] <= t:
                i += 1
            _, stamp, mask = pending[i - 1] if i else (0, -1000, 0)
            fresh = t - stamp <= 60
            signal = status if t >= due else 0
            if signal:
                due = 99999
            act = plc.scan(policy, signal, prior, mask, int(fresh))
            if not act:
                continue
            require(signal and not finished)
            event = dict(
                ms=offset + t,
                response=signal,
                act=act,
                capture=offset + stamp if i else None,
                mask=mask if i else None,
                fresh=fresh,
            )
            trace.log(key, "action", **event)
            decisions.append(event)
            if act == 2:
                journal = await call("Lookup", order)
                status = {"absent": 3, "accepted": 4, "motion_done": 5}[journal]
                due = t + 24
            elif act in (3, 4):
                finished = True
            else:
                require(act == 1 and slot == 1)
        require(finished or decisions[-1]["act"] == 1)
    require(finished)
    parts = json.loads((OUT / (key + ".audit")).read_text())
    n = len(parts) - int(case == "prior_miss")
    result = dict(
        case=case,
        mode=mode,
        period=period,
        prior=prior,
        actions=decisions,
        parts=parts,
        new=n,
        ms=decisions[-1]["ms"],
        close=decisions[-1]["act"] == 3,
    )
    trace.log(key, "audit", ms=16800, parts=parts)
    return result


async def main():
    plc = ctypes.CDLL("/tmp/policy.so")
    plc.reset.restype = None
    plc.scan.argtypes = [ctypes.c_int] * 5
    trace = Record(OUT)
    rclpy.init()
    plant = subprocess.Popen([sys.executable, "-m", "formal.plant"])
    try:
        ros = Bridge()
        async with session(OUT / "orders.db", "control") as (call, _):
            with (OUT / "matrix.jsonl").open("x") as file:
                for period in (20, 10, 50):
                    for case in CASES:
                        for mode in "ABCD":
                            row = await trial(plc, ros, call, trace, case, mode, period)
                            print(
                                json.dumps(row, sort_keys=True), file=file, flush=True
                            )
                        print(period, case, flush=True)
        ros.node.destroy_node()
        print(len(trace.check()), "MCAP events verified")
    finally:
        plant.terminate()
        plant.wait(timeout=10)
        rclpy.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
