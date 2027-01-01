"""Regression checks against the first seven cases, including the recorded holds."""

from collections import defaultdict
import json
from pathlib import Path
import unittest

from rclpy.serialization import deserialize_message
from rclpy.time import Time
import rosbag2_py as bag
from std_msgs.msg import String

from integration.executor import gate
from integration.trace import TOPICS

OUT = Path("/out")


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = Path("integration/evidence/results.jsonl").read_text().splitlines()
        cls.expected = [json.loads(row) for row in rows]
        cls.records = [defaultdict(list) for _ in rows]
        reader = bag.SequentialReader()
        reader.open(
            bag.StorageOptions(uri=str(OUT / "bag"), storage_id="mcap"),
            bag.ConverterOptions("cdr", "cdr"),
        )
        while reader.has_next():
            topic, data, ns = reader.read_next()
            case, delta = divmod(ns - 1_800_000_000_000_000_000, 17_000_000_000)
            ms, remainder = divmod(delta, 1_000_000)
            if remainder or not 0 <= ms <= 16000 or not 0 <= case < len(rows):
                raise ValueError("unexpected record time")
            msg = deserialize_message(data, TOPICS[topic])
            if isinstance(msg, String):
                msg = json.loads(msg.data)
                if (msg["case"], msg["ms"]) != (cls.expected[case]["case"], ms):
                    raise ValueError("event stamp mismatch")
            cls.records[case][topic].append((ms, msg))

    def test_age_limits(self):
        for age, expected in [
            (None, "missing"),
            (-1, "expired"),
            (0, "accept"),
            (100_000_000, "accept"),
            (100_000_001, "expired"),
        ]:
            self.assertEqual(gate(age), expected)

    def test_transform_dispatch(self):
        for i, (row, rec) in enumerate(zip(self.expected, self.records, strict=True)):
            with self.subTest(case=row["case"]):
                transforms = rec["/tf"][0][1].transforms
                self.assertEqual(transforms[-1].child_frame_id, "heartbeat")
                if row["age_ms"] is None:
                    self.assertEqual(len(transforms), 1)
                else:
                    self.assertEqual(transforms[0].child_frame_id, "pickup")
                    stamp = Time.from_msg(transforms[0].header.stamp).nanoseconds
                    self.assertEqual(
                        (1_800_000_000 + i * 17) * 10**9 - stamp, row["age_ms"] * 10**6
                    )
                self.assertEqual(
                    [ms for ms, _ in rec["/targets"]],
                    list(range(0, row["targets"] * 10, 10)),
                )

    def test_actual_and_shadow_decisions(self):
        rows = (OUT / "results.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(row) for row in rows], self.expected)
        for row, rec in zip(self.expected, self.records, strict=True):
            self.assertEqual(
                [
                    (ms, m["actual"], m["shadow"])
                    for ms, m in rec["/events"]
                    if m["kind"] == "decision"
                ],
                [(8000, row["decision"], row["shadow"])],
            )
            self.assertEqual(
                [
                    (ms, m["verified"])
                    for ms, m in rec["/judge"]
                    if m["kind"] == "audit"
                ],
                [(16000, row["verified"])],
            )
            for ms, m in rec["/beams"]:
                self.assertEqual(ms, m["sample_ms"])

    def test_kill_and_continuous_hold(self):
        for rec, stop in zip(self.records[-2:], (3000, 4400), strict=True):
            events = defaultdict(list)
            for _, event in rec["/events"]:
                events[event["kind"]].append(event)
            (kill,) = events["kill"]
            first, second = events["request"]
            self.assertEqual(
                (kill["ms"], kill["exit"], kill["reply"], kill["pid"]),
                (stop, -9, None, first["pid"]),
            )
            self.assertNotEqual(first["pid"], second["pid"])
            self.assertEqual(second["ms"], stop + 500)
            self.assertEqual([r["message"] for r in events["reply"]], ["duplicate"])
            self.assertEqual(
                [r["result"] for r in events["opcua"]],
                ["dispatch", "accepted", "duplicate"],
            )
            self.assertEqual(kill["held"], list(rec["/targets"][-1][1].position))
            held = [
                (ms, list(m.position)) for ms, m in rec["/drive_state"] if ms >= stop
            ]
            self.assertEqual(
                held, [(ms, kill["held"]) for ms in range(stop, 16001, 50)]
            )
            part = {
                ms: m["part_xyz"] for ms, m in rec["/judge"] if m["kind"] == "geometry"
            }
            jaw = dict(rec["/joint_states"])[stop].position[3]
            if stop == 3000:
                self.assertGreater(part[stop][2], 0.12)
                self.assertGreater(part[stop + 500][1] - part[stop][1], 0.001)
                self.assertLess(jaw, 0.013)
            else:
                self.assertLess(part[stop][2], 0.03)
                self.assertGreater(jaw, 0.025)


if __name__ == "__main__":
    unittest.main(verbosity=2)
