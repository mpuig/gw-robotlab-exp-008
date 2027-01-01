# EXP-008 · When the PLC and the robot disagree

**Completed simulation study.** Read the [results](REPORT.md), [frozen comparison](formal/PLAN.md), [corrected decision records](correction/matrix.jsonl) and [reproduction steps](REPRODUCE.md). The cyclic comparison covers 168 orders. Separate studies kill the [supervisor](stream/README.md), [motion executor](integration/README.md) and order worker. There is no physical machine or safety PLC.

**January 1, 2027 correction:** A one-attempt pickup offset leaked into the retry. Read the [paired comparison and regression test](correction/README.md) before using the original files. The locked runner reproduces the original behavior; use `sh correction/run.sh NEW-NAME` for the corrected comparison.

## Pilot 1 · A silent order

The [first pilot](PILOT.md) uses a MuJoCo plant with in-process messages, restart boundaries and worker journal. The later pilots replace these stand-ins in stages.

```sh
uv sync --frozen --python 3.12.11
shasum -a 256 -c UPSTREAM.sha256
.venv/bin/python -B -m unittest
.venv/bin/python -B pilot.py | cmp - evidence/pilot.jsonl
```

Three unchanged files in upstream/ come from [EXP-001](https://github.com/mpuig/gw-robotlab-exp-001)
at 292c6a4bb6ffecb3f9879a95d62d751e868e472a (assets/workcell.xml,
configs/exp001.toml, src/robot_lab/controller.py). The fixture adds a second
block, two pickup locations at ±40 mm and drop locations at ±21 mm in X.
The miss control moves the pickup 50 mm away in Y. Times in the JSONL are
simulated milliseconds; verified part IDs are zero-based. Each line starts a
new world. No reset occurs during recovery.

## Pilot observations

Each cell shows verified parts at 16 s and the final logical decision.
These are designed examples, not incident frequencies.

| First attempt | A: retry | B: journal | C: journal + uncertain-state beams |
|---|---|---|---|
| Control | 1 close | 1 close | 1 close |
| Request lost | 1 close | 1 close | 1 close |
| Reply lost | 2 close | 1 close | 1 close |
| Restart before record | 2 close | 1 help | 1 close |
| Same restart, no reading | 2 close | 1 help | 1 help |
| Missed grasp, normal reply | 0 close | 0 close | 0 close |

A sees the same timeout at 8 s for both message losses. Retrying only works
for one of them. C consults the fixture only when acceptance is uncertain in
outcome. Even C closes an empty order on a normal motion reply. Keep this
counterexample. Next test a separate rule requiring fresh evidence before
**every** closure, including ordinary replies. An occupied beam is not proof
of identity, dwell or full containment. Test preexisting occupancy and stale
readings before generalizing beyond an isolated order.

## Pilot 2 · Kill the order worker

See [development plan](PROCESS-PLAN.md) and [26 traces](evidence/process.jsonl).
Run `.venv/bin/python -B process_pilot.py | cmp - evidence/process.jsonl`.
The child owns an SQLite journal and communicates over local pipes. The
parent owns motion execution, supervision and the independent judge. Host
operations pause simulation. This is not yet PLC or ROS 2 integration.

At 8 s, killing the child during the uncommitted completion update left
`accepted` on disk. After commit the replacement read `motion_done`. Across
14 process kills, all 14 replacement workers rejected a duplicate submission.
Motion continued in the parent after the earlier 4.0 and 4.4 s kills. No
supervisor, motion executor or machine power failure was tested.

| Cases | New deliveries per case | C | D |
|---|---:|---|---|
| Normal, lost request or reply, five kill boundaries | 1 | Close | Close |
| Miss, ordinary reply | 0 | Close | Help |
| Prior delivery, miss, restart before recording | 0 | Close | Help |
| Absent or stale final reading, ordinary reply | 1 | Close | Help |
| Miss, injected fresh false positive | 0 | Close | Close |

D avoided two incorrect closures but withheld two correct ones. A timestamp
check cannot catch a wrong value with a current timestamp. C does not read
the beams on a normal reply, so the injected value only affects D. These
are diagnostic counterexamples, not estimates of operational reliability.

## Pilot 3 · Lose the OPC UA reply during Finish

Run from the repository root on macOS with Python 3.12.11. The transport
uses its own environment, leaving the original physics environment intact.

```sh
uv venv --python 3.12.11 transport/.venv
uv pip sync --python transport/.venv/bin/python transport/requirements.txt
transport/.venv/bin/python -B -m transport.bench | cmp - evidence/transport.jsonl
```

An asyncua client calls Submit, Lookup and Finish on a separate server over
OPC UA TCP. This anonymous, unencrypted development fixture binds exclusively
to IPv4 loopback on an ephemeral port. Do not expose it to a network. Only the
port announcement uses stdout. The kill setting is local to the test process.
The client also runs the simulated motion; Finish records motion completion,
not delivery. The two beams remain local to the client. No PLC or ROS 2 yet.

Each row below ran with both a centered pickup and a deliberately displaced
pickup. In the two crash cases the server dies inside Finish, before it can
send a reply. The runner requires a lost call and a confirmed SIGKILL. Client
warnings about a closed connection during teardown are expected. A fresh
server reopens the same journal, including after orderly control shutdown.

| Server behavior | Finish reply | Recovered state | Repeated Submit |
|---|---|---|---|
| Normal | recorded | motion_done | duplicate |
| Killed before commit | none | accepted | duplicate |
| Killed after commit | none | motion_done | duplicate |

The recovered state was identical for the successful and missed pickups in
each pair. D closed the three deliveries and requested help on the three
misses. Sensor checks at 8 simulated seconds and final geometry at 16 s agreed
on these six examples. Host reconnection time is excluded. The runner supplies
the new endpoint and reconnects explicitly; it does not test service discovery
or unattended recovery. See [all six traces](evidence/transport.jsonl).

## Pilot 4 · IEC decision logic, ROS 2 Jazzy and OPC UA

From the repository root with Docker on Linux ARM64 or Docker Desktop:

```sh
sh stack/bench.sh build
sh stack/bench.sh run first
cmp runs/first/trace/events.jsonl evidence/stack.jsonl
```

Use a new run name each time. The image pins ROS core by digest, matiec by
revision and archive hash, and Python dependencies by version. Apt packages
are not snapshot-pinned. The run has no external network. Build requires the
network. The Python adapter calls the compiled [Structured Text block](stack/order.st)
once per event via a C bridge. This is not a periodic SoftPLC runtime. The block
issues submit, pick, finish, lookup, close or help commands. The adapter owns
OPC UA sessions, isolated order ID P001, reconnection and the duplicate probe.
A ROS 2 Trigger service in a second process executes the motion and returns
simulated beam masks and times. Each service instance is bound to one order;
Trigger does not carry an ID. The judge writes a separate file which the
adapter reads only after the decision.

On six cases matching pilot 3, the block closed three delivered orders and
escalated three misses. Both after-commit crashes recovered motion_done,
including the miss. Both before-commit crashes recovered accepted. All four
repeated submissions were rejected. These are repeat integration checks, not
new physical conditions. The compiled block also passed 96 combinations of
prior and current occupancy, freshness and reply type plus four error paths.

The adapter writes its own event stream to `/gw008/events` using rosbag2_py
and checks every record on readback. The MCAP contains 62 adapter events,
not a raw DDS service capture or OPC UA packet trace. Bag timestamps use host
time. Payload timestamps use simulated milliseconds. Compare the [decoded
events](evidence/stack.jsonl), not binary bag hashes. No physical time passes
in the simulation during host reconnects. Fresh here means sampled at motion
completion, not independently reobserved after network recovery.

The [cyclic comparison](formal/PLAN.md) replaces event-only calls with periodic scans, independently timed observations and controlled delivery delays. The [stream study](stream/README.md) handles multiple order IDs. Neither converts simulated timing into measured production performance.
