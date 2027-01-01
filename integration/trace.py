"""One synthetic, monotonic bag clock; time zero is local to each case."""

from collections import Counter
from hashlib import sha256
import json

import rosbag2_py as bag
from rclpy.serialization import deserialize_message, serialize_message
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from tf2_msgs.msg import TFMessage

TOPICS = {
    "/tf": TFMessage,
    "/joint_states": JointState,
    "/targets": JointState,
    "/drive_state": JointState,
    "/events": String,
    "/beams": String,
    "/judge": String,
}
JOINTS = ["x", "y", "z", "left", "right"]


def digest(h, name, ns, data):
    h.update(name.encode() + ns.to_bytes(8) + data)


class Trace:
    def __init__(self, path):
        self.storage = bag.StorageOptions(uri=str(path), storage_id="mcap")
        self.converter = bag.ConverterOptions("cdr", "cdr")
        self.writer = bag.SequentialWriter()
        self.writer.open(self.storage, self.converter)
        self.hash = sha256()
        for i, (topic, cls) in enumerate(TOPICS.items()):
            kind = cls.__module__.split(".")[0] + "/msg/" + cls.__name__
            self.writer.create_topic(
                bag.TopicMetadata(
                    id=i, name=topic, type=kind, serialization_format="cdr"
                )
            )

    def start(self, name, index):
        self.case = name
        self.base = (1_800_000_000 + index * 17) * 10**9
        self.ms = 0

    @property
    def ns(self):
        return self.base + self.ms * 1_000_000

    def write(self, topic, msg):
        data = serialize_message(msg)
        digest(self.hash, topic, self.ns, data)
        self.writer.write(topic, data, self.ns)

    def event(self, kind, topic="/events", **fields):
        row = dict(case=self.case, order="P001", ms=self.ms, kind=kind, **fields)
        self.write(topic, String(data=json.dumps(row, sort_keys=True)))

    def joints(self, topic, positions):
        msg = JointState(name=JOINTS, position=list(positions))
        msg.header.stamp = Time(nanoseconds=self.ns).to_msg()
        self.write(topic, msg)

    def check(self):
        self.writer.close()
        reader = bag.SequentialReader()
        reader.open(self.storage, self.converter)
        h = sha256()
        counts = Counter()
        while reader.has_next():
            topic, data, ns = reader.read_next()
            digest(h, topic, ns, data)
            msg = deserialize_message(data, TOPICS[topic])
            if isinstance(msg, String):
                json.loads(msg.data)
            if (
                isinstance(msg, JointState)
                and Time.from_msg(msg.header.stamp).nanoseconds != ns
            ):
                raise ValueError("bad joint stamp")
            counts[topic] += 1
        if h.digest() != self.hash.digest() or set(counts) != set(TOPICS):
            raise ValueError("MCAP readback mismatch")
        return dict(counts=counts, digest=h.hexdigest())
