# EXP-008 · What can authorize a second pick?

January 1, 2027 · MuJoCo 3.17.0 · ROS 2 Jazzy · Linux ARM64 and native macOS ARM64

**Keep the order ID. Do not authorize an unattended retry on silence alone.** In this fixture the journal prevented every double delivery in the paired comparison. Its successful motion record did not establish delivery. Even the rule that checked the bin every time incorrectly closed a missed grasp when given a fresh false positive. No rule passed the unattended replacement gate.

**Correction · January 1, 2027.** The original retry inherited a 50 mm pickup error intended only for the first attempt. The tables below use the [corrected run](correction/README.md). A originally had 6 correct and 8 wrong closes per period. The [original matrix](evidence/matrix.jsonl) remains available.

## What was tested

The [initial proposal](https://gravityworks.cc/lab/008-ros-2-plc/) asked about two recovery rules. Four pilot stages led to [four frozen policies](formal/PLAN.md). Their diagnostic cases reuse known failures, not an unseen sample. The primary comparison uses a small simulation-clock software PLC: a compiled IEC 61131-3 Structured Text function block, a C interface and a Python scan scheduler. It runs once every 10, 20 or 50 simulated milliseconds, not in a vendor runtime or a hard real-time loop. ROS 2 carries the motion commands and observations. A loopback OPC UA server persists worker keys in SQLite. Each comparison has its own key; the naive retry issues a new key for the same logical order. MuJoCo runs in another process. See [implementation](formal/matrix.py).

The plant starts with two blocks and one order. Two fixed slots of 8.4 simulated seconds include motion or idle time. Each slot is irrevocable once dispatched. The simulator advances in batches; the scheduler delivers the reply, journal result and samples only when due in simulated time. A receiver cannot stop an accepted pick mid-slot in this matrix. Normal replies arrive at 8.012 s. Timeout occurs at 8.100 s. Lookup adds 24 ms before scan rounding. Motion and journal writes run for real; message loss, delays and withheld updates in the matrix are controlled application events. Actual process kills are separate tests below.

Two ideal downward rays sample the bin every 40 ms, starting at 6 ms, with 12 ms nominal delay. A sample is fresh through 60 ms of age. The initial mask is known. The judge, unavailable to the controller, requires the entire part within the bin for the final second, with 0.1 mm tolerance. It checks 501 states spanning 500 intervals. An eight-corner calculation independently checks the terminal verdict against projected box extents. A warm-up part is excluded. A correct closure requires a close decision and exactly one new verified part at 16.8 s. This is **not** verification at the instant of the claim.

## Paired results

Each row covers the same 14 designed cases at the primary 20 ms scan. The first three columns partition physical outcomes. The next three partition decisions. Withheld is the subset of help requests with one delivery.

| Rule | Zero | One | Two | Correct close | Wrong close | Help | Withheld | Correct closes per simulated slot-hour |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Retry once | 2 | 9 | 3 | 9 | 5 | 0 | 0 | 137.8 |
| B · Query journal | 5 | 9 | 0 | 8 | 3 | 3 | 1 | 122.4 |
| C · Check occupancy if pending | 5 | 9 | 0 | 9 | 4 | 1 | 0 | 137.8 |
| D · Require change on every close | 5 | 9 | 0 | 5 | 1 | 8 | 4 | 76.5 |

Rates divide correct closures by 235.2 simulated seconds per row and multiply by 3,600. They include idle slots but no human recovery, setup, network or host time. They are not plant throughput. Among seven timeouts per policy, A took 8,320 ms from timeout to decision. B, C and D took 40 ms in six and 8,320 ms for the missing request. Help counts as a decision, not successful recovery.

| Case at 20 ms | A | B | C | D |
|---|---|---|---|---|
| Control | OK | OK | OK | OK |
| Request lost | OK | OK | OK | OK |
| Reply lost | Two | OK | OK | OK |
| Accepted, no completion record | Two | Help | OK | OK |
| Miss, ordinary reply | Empty | Empty | Empty | Help |
| Miss, reply lost | OK | Empty | Empty | Help |
| Old part, new miss, pending | OK | Help | Empty | Help |
| Missing reading | OK | OK | OK | Help |
| Stale reading | OK | OK | OK | Help |
| Miss, false positive | Empty | Empty | Empty | Empty |
| Extra sensor delay | OK | OK | OK | OK |
| Block slides off beam | Two | OK | OK | Help |
| Both beams masked | OK | OK | OK | Help |
| Miss, pending | OK | Help | Help | Help |

Empty means a close with zero **new** parts. Two means a close with two. B to C trades one recovered closure for one new error. C to D fixes three wrong closes by escalating, but also withholds four good deliveries. None meets the preregistered zero-error requirement.

## Scan timing

Across 168 rows, the 10 and 50 ms variants repeat the same tasks, not additional independent evidence. A, B and C kept the same counts. D had 6, 5 and 4 correct closes at 10, 20 and 50 ms respectively, one wrong close at each period, and 7, 8 and 9 help requests.

- **Slip:** A deliberate +0.4 N Y force for 80 ms moved the block past the fixed beam. The lookup result became available at 8.124 s. At 8.130 the newest delivered observation was from 8.086 (occupied). At 8.140 and 8.150 it was from 8.126 (clear). D closed at 10 ms and requested help at 20 and 50 ms. Neither position left the bin footprint. The 3D dwell condition briefly reset during the push; terminal scoring allows time to settle.
- **Extra delay:** A sample captured at 7.966 s reached the controller at 8.018. It was 54 ms old at 8.020 and 84 ms old at 8.050. Only the last decision exceeded the age limit. This result depends on phase, not a recommended scan frequency.

## Separate fault boundaries

Do not pool the following rows with the matrix or assume that a policy name transfers across studies.

- [Worker pilots](README.md): SIGKILL during a database update left the order accepted; after commit it left motion_done. In the real OPC UA Finish test both outcomes could lose their reply. Neither state distinguished a grasp from a miss.
- [Supervisor streams](stream/README.md): seven A → B → late A sequences per policy. Both blocks arrived in every sequence. Naive earned 9/14 unique order credits and durable 14/14. When A ran twice it consumed B’s assigned block. A stale reply could also close B before its arrival. Durable recovery combines intent persistence, ticket matching, duplicate handling and sensor changes; effects are not isolated.
- [Pre-record probe](formal/pre_record.py): after preparing the status reply but before returning it for registration, kill the supervisor for A or B. In these four extra streams the naive client earned 2/4 credits and the durable client 4/4. Both physical parts still arrived every time. [Traces](evidence/pre-record.jsonl).
- [Executor and transforms](integration/PLAN.md): fresh and 100 ms transforms were accepted, 101 ms and missing transforms blocked all commands. A fresh frame shifted by 50 mm passed the gate but missed. Killing the executor during transfer or after opening left zero or one verified delivery respectively. Both interruptions requested help and rejected a duplicate after restart. No automatic resumption was tested.

## Limits and reproduction

Two known positions, exclusive bin access, a surviving plant, idealized sensing with injected faults and no mechanical safety system. Neither occupancy nor a durable key proves identity on a shared conveyor. A missing journal row justifies retry here only because durable acceptance precedes dispatch and the lookup is authoritative. The matrix is a simulated cyclic runtime, not a benchmark of a commercial PLC, ros2_control or network reliability. The process tests isolate different failure boundaries. Simultaneous failures, power loss, production loads and operator response remain untested.

See [reproduction instructions](REPRODUCE.md), [plan](formal/PLAN.md), [controller](formal/policy.st) and [all corrected decisions](correction/matrix.jsonl). Development runs and audit replays are excluded from the matrix.
