"""Two irrevocable ROS slot commands per order. Audit outside the response."""

from itertools import product
import json
from pathlib import Path

import mujoco as mj
import numpy as np
import rclpy
from std_msgs.msg import String
from cell import Cell, Judge, OUTPUTS


def mask(c):
    a, b = c.beams(OUTPUTS, 0.12)
    return int(a) + 2 * int(b)


class Audit(Judge):
    def __init__(self, m):
        super().__init__(m)
        self.buffer = np.empty((8401, 2, 12))

    def sample(self, d, tick):
        super().sample(d, tick)
        self.buffer[tick, :, :3] = d.geom_xpos[self.ids]
        self.buffer[tick, :, 3:] = d.geom_xmat[self.ids]

    def check(self):
        corners = np.array(list(product((-1, 1), repeat=3))) * [0.012, 0.015, 0.015]
        lo = np.array([-0.06, 0.07, 0.005]) - 0.0001
        hi = np.array([0.06, 0.17, 0.065]) + 0.0001
        points = (
            self.buffer[:, :, :3, None]
            + self.buffer[:, :, 3:].reshape(-1, 2, 3, 3) @ corners.T
        )
        inside = np.all((points >= lo[:, None]) & (points <= hi[:, None]), axis=(2, 3))
        expected = np.flatnonzero(inside[-501:].all(axis=0)).tolist()
        if self.verified(8400) != expected:
            raise RuntimeError("Independent corner check failed")
        return expected


class Plant:
    def __init__(self, node):
        self.pub = node.create_publisher(String, "/gw008/response", 10)
        node.create_subscription(String, "/gw008/command", self.execute, 10)
        self.latest = None

    def execute(self, msg):
        req = json.loads(msg.data)
        key, case, slot = req["key"], req["case"], req["slot"]
        if slot == 1:
            self.latest = key
            self.c = Cell()
            if case == "prior_miss":
                self.c.advance(Judge(self.c.m), True)
                self.c.tick = 0
                self.c.d.time = 0.5
            self.prior = mask(self.c)
            self.j = Audit(self.c.m)
            self.j.sample(self.c.d, 0)
        c, j = self.c, self.j
        if key != self.latest or c.tick != (slot - 1) * 4200:
            raise RuntimeError("Unexpected command")
        samples = []

        def capture(t):
            if t % 20 == 3:
                samples.append([2 * t, mask(c)])

        miss = (
            case
            in ("miss", "miss_silent", "prior_miss", "false_positive", "uncertain_miss")
            and slot == 1
        )
        stock = c.advance(j, req["pick"], miss, capture)
        for t in range(4001, 4201):
            if case == "slip" and slot == 1:
                c.d.xfrc_applied[c.m.body("part").id, 1] = 0.4 if t <= 4040 else 0
            mj.mj_step(c.m, c.d)
            c.tick += 1
            mj.mj_fwdPosition(c.m, c.d)
            j.sample(c.d, c.tick)
            capture(t)
        if c.d.warning.number.any() or not np.isfinite(c.d.qpos).all():
            raise RuntimeError("Invalid physics state")
        if slot == 2:
            result = j.check()
            if case == "prior_miss" and 0 not in result:
                raise RuntimeError("Warm-up part lost")
            Path("/out", key + ".audit").write_text(json.dumps(result))
        response = dict(
            key=key, slot=slot, stock=stock, baseline=self.prior, samples=samples
        )
        self.pub.publish(String(data=json.dumps(response)))


if __name__ == "__main__":
    rclpy.init()
    node = rclpy.create_node("physical_cell")
    plant = Plant(node)
    rclpy.spin(node)
