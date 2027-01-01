"""Separate pre-record diagnostic; no changes to the frozen stream inventory.

Kill once after the server has assembled the successful status response for
order A or B but before returning it to the supervisor for recording. Both
policies, same identity and credit rules as stream/PLAN.md. Require confirmed
process death, restart and both physical arrivals. Do not pool with stream.
"""

import asyncio
import signal
import sys
from pathlib import Path
from stream import study


class Boundary(study.Stream):
    async def exchange(self, op, id, **fields):
        result = await super().exchange(op, id, **fields)
        if op == "status" and not self.killed and self.case == f"{id}-ready":
            study.require(result["done"] and self.pending is None, "premature stop")
            self.child.kill()
            code = self.child.wait(timeout=5)
            study.require(code == -signal.SIGKILL, "missing stop")
            self.killed = True
            self.log("kill_before_status_return", id=id, code=code)
        return result


if __name__ == "__main__":
    study.CASES = ("A-ready", "B-ready")
    study.Stream = Boundary
    asyncio.run(study.main(Path(sys.argv[1])))
