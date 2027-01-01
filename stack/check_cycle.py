"""Check the generated IEC function block independently of the plant."""

import ctypes
from itertools import product


def check():
    plc = ctypes.CDLL("/tmp/plc/cycle.so")
    plc.reset_cycle.restype = None
    plc.step.argtypes = [ctypes.c_int] * 4
    checked = 0
    for prior, current, fresh, status in product(range(4), range(4), (0, 1), (1, 3, 4)):
        plc.reset_cycle()
        expected = (
            5
            if fresh
            and prior & current == prior
            and current.bit_count() == prior.bit_count() + 1
            else 6
        )
        sequence = [(0, 1), (0, 0), (1, 2), (0, 0), (1, 3)]
        if status != 1:
            sequence.extend([(2, 4), (0, 0)])
        sequence.extend([(status, expected), (status, 0), (0, 0)])
        for response, action in sequence:
            if plc.step(response, fresh, prior, current) != action:
                raise RuntimeError((prior, current, fresh, status, response, action))
        checked += 1
    for prefix in [(0,), (0, 1), (0, 1, 1), (0, 1, 1, 2)]:
        plc.reset_cycle()
        for response in prefix:
            plc.step(response, 1, 0, 1)
        if plc.step(5, 1, 0, 1) != 6 or plc.step(1, 1, 0, 1) != 0:
            raise RuntimeError(prefix)
    print(f"{checked} beam and reply combinations; 4 error transitions verified")


if __name__ == "__main__":
    check()
