"""Isolated motion process; the same parent plant advances before and after SIGKILL."""

import asyncio
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

import mujoco as mj
import rclpy
from geometry_msgs.msg import TransformStamped
from rclpy.time import Time
from std_srvs.srv import Trigger
from tf2_msgs.msg import TFMessage

from cell import Cell, Judge, OUTPUTS
from integration.trace import Trace, JOINTS
from process_pilot import reconcile
from transport.bench import session, require

CASES = {
    "fresh": 0,
    "boundary": 100,
    "stale": 101,
    "missing": None,
    "wrong": 0,
    "kill_transfer": 0,
    "kill_open": 0,
}
KILLS = {"kill_transfer": 3000, "kill_open": 4400}


class Plant:
    def __init__(self, trace):
        self.trace = trace
        self.cell = Cell()
        self.judge = Judge(self.cell.m)
        self.commands = 0
        self.observe()

    def observe(self):
        data = self.cell.d
        positions = [float(data.joint(n).qpos[0]) for n in JOINTS]
        self.trace.joints("/joint_states", positions)
        self.trace.joints("/drive_state", data.ctrl)
        self.trace.event(
            "geometry",
            "/judge",
            part_xyz=data.geom("block").xpos.tolist(),
            spare_xyz=data.geom("second").xpos.tolist(),
        )

    def beams(self):
        reading = self.cell.beams(OUTPUTS, 0.12)
        ms = self.cell.tick * 2
        self.trace.event("sample", "/beams", sample_ms=ms, occupied=reading)
        return ms, reading

    def advance(self, until, target=None):
        c = self.cell
        if target is not None:
            self.commands += 1
            self.trace.joints("/targets", target)
            c.d.ctrl[:] = target
        while self.trace.ms < until:
            mj.mj_step(c.m, c.d)
            c.tick += 1
            mj.mj_fwdPosition(c.m, c.d)
            self.judge.sample(c.d, c.tick)
            self.trace.ms = c.tick * 2
            if c.tick % 25 == 0:
                self.observe()
                self.beams()
        require(
            self.trace.ms == until
            and not c.d.warning.number.any()
            and abs(c.d.time - 0.5 - until / 1000) < 1e-8
        )


def frames(trace, age):
    msg = TFMessage()
    for frame, delay in [("pickup", age), ("heartbeat", 0)]:
        if delay is None:
            continue
        tf = TransformStamped()
        tf.header.frame_id = "world"
        tf.child_frame_id = frame
        tf.header.stamp = Time(nanoseconds=trace.ns - delay * 1_000_000).to_msg()
        tf.transform.rotation.w = 1.0
        if frame == "pickup":
            tf.transform.translation.x = -0.04
            tf.transform.translation.y = -0.17 if trace.case == "wrong" else -0.12
        msg.transforms.append(tf)
    return msg


def dispatch(node, pub, plant, folder, restart=False):
    t = plant.trace
    name = "motion_" + t.case + ("_replacement" if restart else "")
    service = "/" + name + "/pick"
    client = node.create_client(Trigger, service)
    age = 0 if restart else CASES[t.case]
    tf = frames(t, age)
    t.write("/tf", tf)
    parent, child = socket.socketpair()
    with parent, child, parent.makefile("rb") as stream:
        parent.settimeout(10)
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "integration.executor",
                name,
                str(child.fileno()),
                str(folder / "P001.lock"),
                str(t.ns),
            ],
            pass_fds=(child.fileno(),),
        )
        child.close()
        try:
            deadline = time.monotonic() + 12
            while not client.wait_for_service(timeout_sec=0.04):
                require(proc.poll() is None and time.monotonic() < deadline)
                pub.publish(tf)
            t.event("request", service=service, pid=proc.pid)
            future = client.call_async(Trigger.Request())
            decision, age_ns = json.loads(stream.readline())
            t.event("gate", decision=decision, age_ns=age_ns)
            require(age_ns == (None if age is None else age * 1_000_000))
            expected = (
                "duplicate"
                if restart
                else {"missing": "missing", "stale": "expired"}.get(t.case, "accept")
            )
            require(decision == expected)
            if decision == "accept":
                for until in range(10, 8001, 10):
                    plant.advance(until, json.loads(stream.readline()))
                    if until == KILLS.get(t.case):
                        proc.kill()
                        require(proc.wait(timeout=5) == -signal.SIGKILL)
                        rclpy.spin_until_future_complete(node, future, timeout_sec=0.2)
                        require(not future.done())
                        future.cancel()
                        t.event(
                            "kill",
                            pid=proc.pid,
                            exit=proc.returncode,
                            reply=None,
                            held=plant.cell.d.ctrl.tolist(),
                        )
                        return "killed"
                    parent.sendall(b"+")
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)
            require(future.done())
            reply = future.result()
            require(
                reply.message == decision and reply.success == (decision == "accept")
            )
            t.event("reply", message=reply.message, success=reply.success)
            parent.sendall(b"!")
            require(proc.wait(timeout=5) == 0)
            return decision
        finally:
            node.destroy_client(client)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)


async def trial(node, pub, plc, t, folder):
    plant = Plant(t)
    plc.reset_cycle()
    before_ms, before = plant.beams()

    def mask(bits):
        return int(bits[0]) + 2 * int(bits[1])

    def scan(status, current=(False, False), fresh=False):
        cmd = plc.step(status, int(fresh), mask(before), mask(current))
        t.event(
            "scan",
            status=status,
            command=cmd,
            fresh=fresh,
            prior=mask(before),
            current=mask(current),
        )
        return cmd

    async with session(folder / "orders.db", "control") as (call, _):

        async def ua(method):
            result = await call(method)
            t.event("opcua", method=method, result=result)
            return result

        require(scan(0) == 1)
        require(await ua("Submit") == "dispatch")
        require(scan(1) == 2)
        result = await asyncio.to_thread(dispatch, node, pub, plant, folder)
        replacement = None
        if result == "killed":
            plant.advance(t.ms + 500)
            require(await ua("Lookup") == "accepted")
            require(await ua("Submit") == "duplicate")
            replacement = await asyncio.to_thread(
                dispatch, node, pub, plant, folder, True
            )
        plant.advance(8000)
        now, current = plant.beams()
        shadow = reconcile(before, (now, current), t.ms)
        if result == "accept":
            require(scan(1) == 3)
            require(await ua("Finish") == "recorded")
            command = scan(1, current, before_ms == 0 and now == t.ms)
        else:
            command = scan(5)
        require(command in (5, 6) and scan(0) == 0)
        decision = {5: "close", 6: "help"}[command]
        t.event("decision", actual=decision, shadow=shadow)
    plant.advance(16000)
    verified = plant.judge.verified(plant.cell.tick)
    row = dict(
        case=t.case,
        age_ms=CASES[t.case],
        result=result,
        restart_probe=replacement,
        targets=plant.commands,
        decision=decision,
        shadow=shadow,
        verified=verified,
    )
    t.event("audit", "/judge", verified=verified)
    require(
        plant.commands
        == (0 if result in ("expired", "missing") else KILLS.get(t.case, 8000) // 10)
    )
    return row


async def main(out):
    plc = ctypes.CDLL("/tmp/plc/cycle.so")
    plc.reset_cycle.restype = None
    plc.step.argtypes = [ctypes.c_int] * 4
    t = Trace(out / "bag")
    rclpy.init(args=[])
    node = rclpy.create_node("integration_adapter")
    pub = node.create_publisher(TFMessage, "/tf", 10)
    rows = []
    try:
        for i, name in enumerate(CASES):
            t.start(name, i)
            with tempfile.TemporaryDirectory() as folder:
                row = await trial(node, pub, plc, t, Path(folder))
                print(json.dumps(row), flush=True)
                rows.append(row)
        check = t.check()
        check["plan_sha256"] = sha256(
            Path("integration/PLAN.md").read_bytes()
        ).hexdigest()
        (out / "check.json").write_text(
            json.dumps(check, indent=2, sort_keys=True) + "\n"
        )
        (out / "results.jsonl").write_text(
            "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)
        )
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
