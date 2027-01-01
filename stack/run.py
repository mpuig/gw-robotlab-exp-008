"""End-to-end development adapter, one simulated order at a time."""

import asyncio
import ctypes
import json
from pathlib import Path
import signal
import sys
import tempfile
import time

from asyncua import ua
import rclpy
from rclpy.serialization import deserialize_message, serialize_message
import rosbag2_py as bag
from std_msgs.msg import String
from std_srvs.srv import Trigger

from transport.bench import session, require


class Trace:
    def __init__(self, out):
        self.storage = bag.StorageOptions(uri=str(out / "events"), storage_id="mcap")
        self.converter = bag.ConverterOptions("cdr", "cdr")
        self.writer = bag.SequentialWriter()
        self.writer.open(self.storage, self.converter)
        self.topic = "/gw008/events"
        self.writer.create_topic(
            bag.TopicMetadata(
                id=0,
                name=self.topic,
                type="std_msgs/msg/String",
                serialization_format="cdr",
            )
        )
        self.events = []

    def log(self, name, kind, **data):
        event = dict(case=name, order="P001", kind=kind, **data)
        self.events.append(event)
        payload = serialize_message(String(data=json.dumps(event, sort_keys=True)))
        self.writer.write(self.topic, payload, time.time_ns())

    def check(self):
        self.writer.close()
        reader = bag.SequentialReader()
        reader.open(self.storage, self.converter)
        rows = []
        while reader.has_next():
            topic, payload, _ = reader.read_next()
            require(topic == self.topic)
            rows.append(json.loads(deserialize_message(payload, String).data))
        require(rows == self.events)
        return rows


def pick(node, client):
    require(client.wait_for_service(timeout_sec=12))
    future = client.call_async(Trigger.Request())
    rclpy.spin_until_future_complete(node, future, timeout_sec=15)
    require(future.done() and future.result().success)
    return json.loads(future.result().message)


async def order(node, plc, trace, folder, fault, mode):
    name = fault + "_" + mode
    client = node.create_client(Trigger, "/gw008/" + name + "/pick")
    judge = folder / "judge.json"
    db = folder / "orders.db"
    plant = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "stack.plant",
        name,
        str(judge),
        mode,
        stdin=asyncio.subprocess.PIPE,
    )
    plc.reset_cycle()
    prior = current = fresh = 0

    def scan(status, expected):
        action = plc.step(status, fresh, prior, current)
        trace.log(name, "scan", response=status, command=action)
        require(action in expected)
        return action

    try:
        async with session(db, fault) as (call, server):
            scan(0, [1])
            result = await call("Submit")
            trace.log(name, "submit", result=result)
            scan(1 if result == "dispatch" else 5, [2])
            sample = await asyncio.to_thread(pick, node, client)
            plant.stdin.close()
            trace.log(name, "motion", **sample)
            prior = sample["prior"]["mask"]
            current = sample["current"]["mask"]
            fresh = int(
                sample["current"]["ms"] == sample["end_ms"]
                and sample["prior"]["ms"] == 0
            )
            scan(1, [3])
            try:
                reply = await call("Finish")
            except (ConnectionError, TimeoutError, ua.UaError):
                require(await asyncio.wait_for(server.wait(), 5) == -signal.SIGKILL)
                reply = None
            trace.log(name, "finish", reply=reply)
        require((reply == "recorded") if fault == "control" else reply is None)
        if reply is None:
            scan(2, [4])
            async with session(db, "control") as (call, _):
                state = await call("Lookup")
                duplicate = await call("Submit")
                trace.log(name, "recovery", state=state, repeat=duplicate)
                require(
                    duplicate == "duplicate"
                    and state
                    == ("accepted" if fault == "before_commit" else "motion_done")
                )
                response = {"accepted": 3, "motion_done": 4}[state]
        else:
            response = 1
        command = scan(response, [5, 6])
        scan(0, [0])
        require(await asyncio.wait_for(plant.wait(), 5) == 0)
        parts = json.loads(judge.read_text())
        trace.log(name, "audit", verified_parts=parts, sim_ms=16000)
        require(parts == ([] if mode == "miss" else [0]))
        require(command == (5 if parts else 6))
    finally:
        node.destroy_client(client)
        if plant.returncode is None:
            plant.kill()
            await plant.wait()


async def main(out):
    out.mkdir()
    plc = ctypes.CDLL("/tmp/plc/cycle.so")
    plc.reset_cycle.restype = None
    plc.step.argtypes = [ctypes.c_int] * 4
    trace = Trace(out)
    rclpy.init(args=[])
    node = rclpy.create_node("order_adapter")
    try:
        for fault in ("control", "before_commit", "after_commit"):
            for mode in ("centered", "miss"):
                with tempfile.TemporaryDirectory() as folder:
                    await order(node, plc, trace, Path(folder), fault, mode)
        rows = trace.check()
        (out / "events.jsonl").write_text(
            "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)
        )
        print(f"6 cases verified; {len(rows)} events read back from MCAP")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
