"""Single-order Trigger server. Only the child interpolates setpoints."""

from pathlib import Path
import json
import os
import socket
import sys
import time
import tomllib

import rclpy
from rclpy.time import Time
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformException, TransformListener

from upstream.controller import Observation, Scripted


def gate(age_ns):
    if age_ns is None:
        return "missing"
    return "accept" if 0 <= age_ns <= 100_000_000 else "expired"


def motion(x, y):
    config = tomllib.loads(Path("upstream/exp001.toml").read_text())
    script = Scripted(config, "wide")
    for i in range(1, 9):
        _, dest, *rest = script.points[i]
        script.points[i] = (x, y, *rest) if i <= 4 else (-0.021, dest, *rest)
    for tick in range(0, 4000, 5):
        obs = Observation(tick, (), (), script.schedule.phase(tick))
        yield script.act(obs).targets_m


def serve(name, fd, fence, now_ns):
    channel = socket.socket(fileno=int(fd))
    channel.settimeout(10)
    rclpy.init(args=[])
    node = rclpy.create_node(name)
    buffer = Buffer()
    listener = TransformListener(buffer, node)
    deadline = time.monotonic() + 10
    while not buffer.can_transform("world", "heartbeat", Time()):
        if time.monotonic() >= deadline:
            raise TimeoutError("no TF heartbeat")
        rclpy.spin_once(node, timeout_sec=0.1)

    done = False

    def pick(request, response):
        nonlocal done
        age = None
        try:
            tf = buffer.lookup_transform("world", "pickup", Time())
            age = int(now_ns) - Time.from_msg(tf.header.stamp).nanoseconds
        except TransformException:
            pass
        decision = gate(age)
        if decision == "accept":
            try:
                with open(fence, "x") as marker:
                    marker.write("P001\n")
                    marker.flush()
                    os.fsync(marker.fileno())
            except FileExistsError:
                decision = "duplicate"
        channel.sendall(json.dumps([decision, age]).encode() + b"\n")
        if decision == "accept":
            p = tf.transform.translation
            for target in motion(p.x, p.y):
                channel.sendall(json.dumps(target).encode() + b"\n")
                if channel.recv(1) != b"+":
                    raise ConnectionError("no plant acknowledgment")
            response.success = True
        done = True
        response.message = decision
        return response

    node.create_service(Trigger, "/" + name + "/pick", pick)
    try:
        while not done:
            rclpy.spin_once(node, timeout_sec=1)
        if channel.recv(1) != b"!":
            raise ConnectionError("missing receipt")
    finally:
        listener.unregister()
        node.destroy_node()
        channel.close()
        rclpy.shutdown()


if __name__ == "__main__":
    serve(*sys.argv[1:])
