"""Logical transport only. Emit one reproducible development trace per case."""

import json
from cell import Cell, Judge, OUTPUTS

FAULTS = ("control", "request_lost", "reply_lost", "before_record", "no_read", "miss")
ORDER = "P001"


def recover(rule, reply, journal, beams):
    if reply:
        return "close"
    if rule == "A" or journal is None:
        return "retry"
    if journal == "motion_done":
        return "close"
    if rule == "C" and beams is not None and sum(beams) == 1:
        return "close"
    return "help"


def trial(rule, fault):
    if rule not in ("A", "B", "C") or fault not in FAULTS:
        raise ValueError((rule, fault))
    c = Cell()
    judge = Judge(c.m)
    journal = {}
    log = []

    def event(kind, value):
        log.append((c.tick * 2, kind, value))

    def attempt(injection):
        event("send", ORDER)
        if injection == "request_lost":
            c.advance(judge)
            return False
        journal[ORDER] = "accepted"
        event("accepted", ORDER)
        slot = c.advance(judge, True, injection == "miss")
        event("motion_end", slot)
        if injection in ("before_record", "no_read"):
            event("worker_restart", ORDER)
            return False
        journal[ORDER] = "motion_done"
        event("recorded", ORDER)
        return injection != "reply_lost"

    reply = attempt(fault)
    event("reply" if reply else "timeout", ORDER)
    record = beams = None
    if not reply and rule != "A":
        record = journal.get(ORDER)
        event("lookup", record)
        if rule == "C" and record == "accepted":
            beams = None if fault == "no_read" else c.beams(OUTPUTS, 0.12)
            event("bin_beams", beams)
    decision = recover(rule, reply, record, beams)
    event("decision", decision)
    if decision == "retry":
        reply = attempt("control")
        decision = "close" if reply else "help"
        event("reply" if reply else "timeout", ORDER)
        event("decision", decision)
    else:
        c.advance(judge)
    parts = judge.verified(c.tick)
    return dict(
        rule=rule,
        fault=fault,
        events=log,
        verified_parts=parts,
        decision=decision,
        incorrect_closure=decision == "close" and len(parts) != 1,
    )


if __name__ == "__main__":
    for scenario in FAULTS:
        for policy in "ABC":
            print(json.dumps(trial(policy, scenario), sort_keys=True))
