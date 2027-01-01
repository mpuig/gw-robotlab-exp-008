"""Local crash injection at simulated checkpoints; no wall-time scoring."""

from contextlib import ExitStack
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from cell import Cell, Judge, OUTPUTS
from pilot import ORDER, recover

STOPS = {
    "before_open": 2000,
    "after_open": 2200,
    "before_record": 4000,
    "prior_miss": 4000,
}
CASES = (
    "control",
    "request_lost",
    "reply_lost",
    "miss",
    *STOPS,
    "uncommitted",
    "committed",
    "absent",
    "stale",
    "false_positive",
)


class Worker:
    def __init__(self, stack, path):
        self.stack = stack
        self.path = path
        self.start()

    def start(self):
        self.child = self.stack.enter_context(
            subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).with_name("order_worker.py")),
                    self.path,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
        )

    def call(self, op):
        print(json.dumps([op, ORDER]), file=self.child.stdin, flush=True)
        return json.loads(self.child.stdout.readline())

    def restart(self):
        self.child.kill()
        if self.child.wait(timeout=5) != -signal.SIGKILL:
            raise RuntimeError("Worker did not die at the requested boundary")
        self.start()
        state = self.call("lookup")
        if self.call("submit") != "duplicate":
            raise RuntimeError("Repeated dispatch after restart")
        return state


def reconcile(before, after, now):
    if after is None or after[0] != now:
        return "help"
    changes = [int(b) - int(a) for a, b in zip(before, after[1], strict=True)]
    return "close" if sorted(changes) == [0, 1] else "help"


def trial(rule, fault):
    if rule not in ("C", "D") or fault not in CASES:
        raise ValueError((rule, fault))
    cell = Cell()
    judge = Judge(cell.m)
    if fault == "prior_miss":
        cell.advance(judge, True)
    prior = judge.verified(cell.tick)
    start = cell.tick
    before = cell.beams(OUTPUTS, 0.12)
    events = []

    def log(name, value):
        events.append([(cell.tick - start) * 2, name, value])

    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        worker = Worker(stack, Path(temp) / "orders.db")
        log("baseline", before)
        for attempt in (1, 2):
            reply = False
            log("request", ORDER)
            if fault == "request_lost" and attempt == 1:
                cell.advance(judge)
            else:
                if worker.call("submit") != "dispatch":
                    raise RuntimeError("Unexpected duplicate")
                log("dispatch", ORDER)

                def checkpoint(tick):
                    if tick == STOPS.get(fault):
                        log("restart_and_duplicate_check", worker.restart())

                cell.advance(
                    judge,
                    True,
                    fault in ("miss", "prior_miss", "false_positive"),
                    checkpoint,
                )
                if fault not in STOPS:
                    worker.call("prepare_done")
                    if fault == "uncommitted":
                        log("restart_and_duplicate_check", worker.restart())
                    else:
                        worker.call("commit")
                        if fault == "committed":
                            log("restart_and_duplicate_check", worker.restart())
                        else:
                            reply = fault != "reply_lost"
            log("reply" if reply else "timeout", ORDER)
            record = None if reply else worker.call("lookup")
            if not reply:
                log("journal", record)
                if record is None and attempt == 1:
                    log("decision", "retry")
                    continue
            if rule == "C" and (reply or record == "motion_done"):
                decision = "close"
            else:
                now = (cell.tick - start) * 2
                sample = (now, cell.beams(OUTPUTS, 0.12))
                if fault == "absent":
                    sample = None
                elif fault == "stale":
                    sample = (0, before)
                elif fault == "false_positive":
                    sample = (now, (True, False))
                log("reading", sample)
                decision = (
                    reconcile(before, sample, now)
                    if rule == "D"
                    else recover("C", reply, record, sample[1])
                )
            log("decision", decision)
            break
    if cell.tick - start == 4000:
        cell.advance(judge)
    new = sorted(set(judge.verified(cell.tick)) - set(prior))
    return dict(
        rule=rule,
        fault=fault,
        events=events,
        prior=prior,
        new=new,
        decision=decision,
        incorrect_closure=decision == "close" and len(new) != 1,
    )


if __name__ == "__main__":
    for case in CASES:
        for policy in "CD":
            print(json.dumps(trial(policy, case), sort_keys=True))
