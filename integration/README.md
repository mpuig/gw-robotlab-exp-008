# EXP-008 · What survives an executor restart?

The IEC block asked for help after **both** executor deaths. In one case it was still holding the part above the table. In the other the part was already in the bin. The order journal said `accepted` in both cases. Neither replacement sent a setpoint.

## Results

Seven isolated orders from the [frozen plan](PLAN.md). `Targets` counts setpoints applied, not completed picks. The last two rows are executor restarts, not packet losses. `D` is a **shadow** comparison of the output beams at 0 and 8 s, never the PLC decision. The judge checked both parts at 16 s, requiring a continuous final second inside the bin.

| Case | TF age (ms) | Executor | Targets | IEC at 8 s | D | Parts |
|---|---:|---|---:|---|---|---:|
| Fresh | 0 | completed | 800 | close | close | 1 |
| Boundary | 100 | completed | 800 | close | close | 1 |
| Stale | 101 | rejected | 0 | help | help | 0 |
| Pickup withheld | — | rejected | 0 | help | help | 0 |
| Wrong pickup Y (−50 mm) | 0 | completed | 800 | help | help | 0 |
| Killed during transfer | 0 | interrupted at 3.0 s | 300 | help | help | 0 |
| Killed after opening | 0 | interrupted at 4.4 s | 440 | help | close | 1 |

- **TF cases:** 2/5 exactly one, 3 missing, 0 duplicates, 2 verified closes, 0 incorrect closes, 3 help. Freshness did not validate calibration.
- **Restarts:** 1/2 exactly one, 1 missing, 0 duplicates, 0 verified closes, 0 incorrect closes, 2 help. The part center was at z = 133.36 mm at the transfer kill and 133.15 mm at 16 s. After opening it was at 20.00 mm at both checks. Held left finger targets were 10.00 and 25.9705 mm, respectively.
- **All seven:** 3 exactly one, 4 missing, 0 duplicates, 2 verified closes, 0 incorrect closes, 5 unresolved. No orders excluded. The shadow rule would change only the last row. That is not evidence that closing on a beam is generally safe.

## What ran

The adapter runs the existing compiled [IEC block](../stack/order.st) on events and calls the existing OPC UA server on loopback. A separate ROS 2 Jazzy `Trigger` server generates the script. It listens for a dynamic `/tf` message with a heartbeat and looks up `world ← pickup` in a real tf2 buffer. The heartbeat distinguishes an intentionally missing transform from discovery failure. It uses the latest transform's X and Y, not just a Boolean. The age check uses a simulated dispatch timestamp supplied at process startup. There is no in-flight TF watchdog.

The executor sends one target at a time over a private socket and waits for the plant to step five times before continuing. At each injected stop the parent withholds that acknowledgment, confirms SIGKILL and checks for an absent ROS reply over 200 host ms. The parent steps the same MuJoCo data at 2 ms throughout the trial, holding the last target. At +500 simulated ms it queries the order and challenges the server (`duplicate`), then starts a new executor with a new service name, fresh TF, and the same exclusive-create order marker. A direct ROS duplicate probe also returns `duplicate`. The marker survives child death, not necessarily power loss. No resumed trajectory or automatic retry. The IEC block receives phase-2 error status, not a fabricated completion. The judge runs alongside the plant; its geometry and dwell count are never decision inputs.

This is a bounded integration check, not the entire public protocol. P001 is bound by the adapter, not carried by Trigger. The first pickup is fixed even though a spare is present. No worker or supervisor restart, lost-message comparison, autonomous reconnection, periodic PLC, clock skew, host-time recovery rate, or safety claim. Physics advances only when stepped, not during host setup or networking. The 8 s decision and 16 s scoring times are fixed horizons, not measured recovery latency.

## Repeat and inspect

From the repository root with `gw008:dev` present:

```sh
docker build -t gw008:integration integration
sh integration/run.sh repeat
cmp runs/integration-repeat/results.jsonl integration/evidence/results.jsonl
```

Use a new suffix each time. Only the derived image build needs network access (apt packages are not snapshot-pinned). Runtime: no external network, two CPUs, 2 GiB, read-only source mounts and a fresh writable output. The script compiles the block, runs all cases, checks serialized readback, runs four regression tests and prints `ros2 bag info`. The OPC UA session timeout negotiation warning is expected.

Open `runs/integration-checked/bag/bag_0.mcap` locally in Foxglove, or use the repeat directory. Import [layout.json](layout.json) from the Layouts menu. If panel defaults differ, add Raw Messages for `/tf`, `/events`, `/beams`, `/judge` and plot `/targets.position[3]`, `/drive_state.position[3]`, `/joint_states.position[3]` (left jaw, meters). Index 2 is wrist Z. `/targets` stops at death; `/drive_state` shows the held control vector and `/joint_states` the physical response. Each case starts 17 s after the previous one on a synthetic clock: start offsets **0, 17, 34, 51, 68, 85, 102 s**. Pause at **88.0** and **106.4 s** for kills; inspect the replacement replies 0.5 s later. Use message history for events sharing a timestamp. The withheld row has only the heartbeat in its TF message; do not infer availability from Foxglove's accumulated frame tree.

The adapter records one logical TF input per dispatch (not discovery repeats), all applied targets, 50 ms joint/control/geometry snapshots, timestamped beams including decision samples, and JSON service, OPC UA and IEC events. This is rosbag2 MCAP, not packet capture or native service introspection. Foxglove GUI import was not tested.

## Evidence

The first run (`runs/integration-first/`) and the checked repeat (`runs/integration-checked/`, with additional drive readback) produced byte-identical [case rows](evidence/results.jsonl). These are repeats, not 14 independent orders. The repeat passed all four tests and rosbag2 read back **12,230 messages**, including 3,140 targets and nine logical TF inputs. [Readback counts and digest](evidence/check.json) cover topic name, timestamp and CDR bytes in sequence. [File checksums](evidence/SHA256SUMS) identify this local bag, the plan and the compact results. Bags are under ignored `runs/`; use the case rows for regression comparisons because process IDs can vary.
