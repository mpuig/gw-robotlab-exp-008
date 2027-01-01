# Two orders, one bin, a restarted supervisor

**Both parts reached the bin in all 14 streams. That did not mean both orders
were fulfilled.** The durable supervisor earned 14 of 14 possible order credits;
the naive supervisor earned 9. These are fixed development cases, not rates.

| Scenario | Naive credits | Durable credits | What happened with naive recovery |
|---|---:|---:|---|
| Control | 2/2 | 2/2 | Late A triggered a request with no stock. |
| Kill on A, before and after release | 2/4 | 4/4 | Repeating A consumed B's part in both streams. |
| Kill on B, before and after release | 2/4 | 4/4 | B arrived, but retry found no stock and requested help. |
| Hold B status 150 ms | 2/2 | 2/2 | Same as control. |
| Hold and replay A status for B | 1/2 | 2/2 | B closed at 8 simulated seconds, before its arrival at 16 s. |

The naive policy remembered only the last closed ID. It recognized late A in
4/7 streams (when B never closed), made seven extra submissions overall, and
requested help seven times. It made one invalid close. The durable policy
recognized all seven duplicates with no extra submissions, help, or invalid
closes. It recovered pending IDs from SQLite, checked executor status, rejected
the stale ticket, and required an output beam change. This compares bundles of
checks, not the isolated benefit of any single check.

## What ran

[Plan](PLAN.md) and [pre-score freeze](FROZEN.sha256). A separate client process
used actual OPC UA TCP sessions to fetch orders, submit work, read status and
report decisions. The anonymous, unencrypted server bound to loopback only.
It retained the queue, motion executor, and MuJoCo world. Each A → B → A stream
started fresh; the two motions shared one uninterrupted world. Across eight
SIGKILLs the simulator confirmed either both fingers touching the part at
4.0 s into motion or only the bin floor touching it at 4.4 s. The executor
finished while the supervisor was dead. Replacements opened the same database
and established new sessions. `status_generated` does not imply receipt.

The independent judge checked identity and one second of continuous geometric
containment. It credited A only for part 0 and B only for part 1, once each,
under the correct dispatch and verified at close. A still earned its one credit
when its retry also consumed B's part; the second arrival was misassigned, not
another credit. No judge data went back to the client. Output beams alone
cannot prove identity. This assumes a single writer, surviving executor and
reliable sensors. The replay was a stale application payload inside a valid
UA response. The injected waits measured 150.12–151.05 ms on the host; physics
advanced only during scripted motions. No network, real-time, hardware or
power-loss guarantees follow.

## Reproduce

From the repo root with the existing native `transport/.venv` (Python 3.12.11,
asyncua 3.0.1, MuJoCo 3.17.0). Use a new output directory each time.

```sh
shasum -a 256 -c stream/FROZEN.sha256
py=transport/.venv/bin/python
"$py" -B -m unittest stream.test_study
"$py" -B -m stream.study runs/stream-repro
"$py" -B -m stream.check runs/stream-repro/traces.jsonl
```

The session timeout negotiation warnings are expected. [First-run traces](traces.jsonl)
include process IDs, kill contacts, restart rows, tickets, reports and judge
outcomes; one tick is 2 simulated ms. SQLite files stay under the run directory.
The post-run checker matched a second run event for event after normalizing
process IDs and host wait durations. The repeat is not pooled into the table.
