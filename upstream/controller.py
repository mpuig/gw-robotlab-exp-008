"""No simulator imports. The supervisor owns phase boundaries, not feedback."""

from bisect import bisect_right
from dataclasses import dataclass
from typing import Protocol

PHASES = [
    "prepare",
    "descend",
    "close",
    "lift",
    "transfer",
    "lower",
    "release",
    "retract",
    "return",
    "hold",
]


@dataclass(frozen=True)
class Observation:
    tick: int
    joint_positions: tuple[float, ...]
    joint_velocities: tuple[float, ...]
    phase: str


@dataclass(frozen=True)
class Action:
    targets_m: tuple[float, ...]


class Controller(Protocol):
    def reset(self) -> None: ...
    def act(self, obs: Observation) -> Action: ...


def targets(x, y, z, gap_mm):
    # Both finger axes point outwards. Each coordinate is half the full gap.
    return (x, y, z, gap_mm / 2000, gap_mm / 2000)


class Schedule:
    def __init__(self, c):
        self.ends = [round(t / c["dt_s"]) for t in c["phase_ends_s"]]

    def phase(self, tick):
        return PHASES[min(9, bisect_right(self.ends, tick))]


class Scripted:
    def __init__(self, c, name):
        self.schedule = Schedule(c)
        x, y, z = c["park_m"]
        low, drop, dest = c["pickup_z_m"], c["release_z_m"], c["bin_y_m"]
        a, b = c["controllers"][name]["opening_mm"], c["closed_mm"]
        self.points = [
            targets(x, Y, Z, G)
            for Y, Z, G in [
                (y, z, 40),
                (y, z, a),
                (y, low, a),
                (y, low, b),
                (y, z, b),
                (dest, z, b),
                (dest, drop, b),
                (dest, drop, a),
                (dest, z, a),
                (y, z, a),
                (y, z, a),
            ]
        ]

    def reset(self):
        # Stateless: interpolate from the script, never the previous episode.
        pass

    def act(self, obs):
        i = PHASES.index(obs.phase)
        start = self.schedule.ends[i - 1] if i else 0
        u = (obs.tick - start) / (self.schedule.ends[i] - start)
        s = u * u * (3 - 2 * u)
        return Action(
            tuple(a + (b - a) * s for a, b in zip(self.points[i], self.points[i + 1], strict=False))
        )
