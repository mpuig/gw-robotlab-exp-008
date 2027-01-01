"""One isolated order per node. The judge writes a sidecar, never a service field."""

import json
from pathlib import Path
import sys

import rclpy
from std_srvs.srv import Trigger
from cell import Cell, Judge, OUTPUTS


def read(cell):
    left, right = cell.beams(OUTPUTS, 0.12)
    return dict(ms=cell.tick * 2, mask=int(left) + 2 * int(right))


def main(name, path, mode):
    rclpy.init(args=[])
    node = rclpy.create_node("plant_" + name)
    cell = Cell()
    judge = Judge(cell.m)
    executed = False

    def pick(request, response):
        nonlocal executed
        if executed:
            response.success = False
            response.message = "already dispatched"
            return response
        executed = True
        prior = read(cell)
        cell.advance(judge, True, mode == "miss")
        response.message = json.dumps(
            dict(prior=prior, current=read(cell), end_ms=cell.tick * 2)
        )
        response.success = True  # Script completed, not a delivery verdict.
        return response

    node.create_service(Trigger, "/gw008/" + name + "/pick", pick)
    try:
        while not executed:
            rclpy.spin_once(node, timeout_sec=1)
        cell.advance(judge)
        Path(path).write_text(json.dumps(judge.verified(cell.tick)))
        # Keep the DDS writer alive until the adapter confirms receipt.
        sys.stdin.readline()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main(*sys.argv[1:])
