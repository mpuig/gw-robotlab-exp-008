"""Two-part fixture. The evaluator never supplies feedback to the worker."""

import copy
from pathlib import Path
import tomllib
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

from upstream.controller import Observation, Scripted

ROOT = Path(__file__).parent / "upstream"
CONFIG = tomllib.loads((ROOT / "exp001.toml").read_text())
INPUTS = (-0.04, 0.04)
OUTPUTS = (-0.021, 0.021)
PARTS = ("block", "second")


def model():
    root = ET.parse(ROOT / "workcell.xml").getroot()
    world = root.find("worldbody")
    first = world.find("body[@name='part']")
    first.find("geom").set("group", "3")
    second = copy.deepcopy(first)
    second.set("name", "spare")
    second.find("freejoint").set("name", "free2")
    second.find("geom").set("name", PARTS[1])
    world.append(second)
    for body, x in zip((first, second), INPUTS, strict=True):
        body.set("pos", f"{x} -.12 .015")
    return mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))


class Judge:
    def __init__(self, m):
        self.ids = [m.geom(n).id for n in PARTS]
        self.size = m.geom_size[self.ids]
        self.site = m.site("interior").id
        self.since = np.full(2, -1)

    def sample(self, data, tick):
        # Axis-aligned bin; project each rotated box onto all three axes.
        rotations = data.geom_xmat[self.ids].reshape(2, 3, 3)
        radii = np.einsum("ijk,ik->ij", np.abs(rotations), self.size)
        offsets = np.abs(data.geom_xpos[self.ids] - data.site_xpos[self.site])
        inside = np.all(
            offsets + radii <= data.model.site_size[self.site] + 0.0001, axis=1
        )
        self.since[~inside] = -1
        self.since[inside & (self.since < 0)] = tick

    def verified(self, tick):
        return [i for i, start in enumerate(self.since) if 0 <= start <= tick - 500]


class Cell:
    def __init__(self):
        self.m = model()
        self.d = mj.MjData(self.m)
        self.d.ctrl[:] = (0, -0.12, 0.14, 0.020, 0.020)
        for name, value in zip(
            ("x", "y", "z", "left", "right"), self.d.ctrl, strict=True
        ):
            self.d.joint(name).qpos[0] = value
        mj.mj_step(self.m, self.d, nstep=250)
        mj.mj_forward(self.m, self.d)
        self.script = Scripted(CONFIG, "wide")
        self.tick = 0

    def beams(self, xs, y):
        # Ideal downward photoeyes, sensitive only to the two workpieces.
        mask = np.array([0, 0, 0, 1, 0, 0], dtype=np.uint8)

        def hit(x):
            distance = mj.mj_ray(
                self.m,
                self.d,
                np.array([x, y, 0.080]),
                np.array([0.0, 0.0, -1.0]),
                mask,
                False,
                -1,
                np.empty(1, np.int32),
            )
            return 0 <= distance < 0.079

        return tuple(hit(x) for x in xs)

    def motion(self, slot, miss):
        points = self.script.points
        for i, (_, y, z, a, b) in enumerate(points):
            x = (
                INPUTS[slot]
                if i in (1, 2, 3, 4)
                else OUTPUTS[slot]
                if i in (5, 6, 7, 8)
                else 0
            )
            points[i] = (x, -0.17 if miss and 1 <= i <= 4 else y, z, a, b)

    def advance(self, judge, attempt=False, miss=False, checkpoint=None):
        slot = None
        if attempt:
            slot = self.beams(INPUTS, -0.12).index(True)
            self.motion(slot, miss)
        for t in range(4000):
            if attempt and t % 5 == 0:
                obs = Observation(t, (), (), self.script.schedule.phase(t))
                self.d.ctrl[:] = self.script.act(obs).targets_m
            mj.mj_step(self.m, self.d)
            self.tick += 1
            # mj_step advances qpos after computing Cartesian poses.
            mj.mj_fwdPosition(self.m, self.d)
            judge.sample(self.d, self.tick)
            if checkpoint is not None:
                checkpoint(t + 1)
        if (
            self.d.warning.number.any()
            or abs(self.d.time - 0.5 - self.tick * 0.002) > 1e-8
        ):
            raise RuntimeError("Invalid simulation")
        return slot
