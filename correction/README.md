# Correction · January 1, 2027

The gripper missed by 50 mm. I cleared the flag that caused the miss. Where should the gripper go next?

| Pick | Intended pickup Y | Original command | Corrected command |
|---|---:|---:|---:|
| First, with fault | −170 mm | −170 mm | −170 mm |
| Retry, fault cleared | −120 mm | −170 mm | −120 mm |

In `Cell.motion`, `points` refers to the active script's list. The first call overwrote Y in four waypoints. The second call used `else y`, reading from that same list. The PLC asked for the right operation, but the motion generator had lost the nominal coordinates. Replaying the archive confirmed reproducibility, not the duration of the injected fault.

While preparing EXP-023 I isolated the carryover in a native replay, then [locked a correction](PLAN.md) before re-running the entire ROS 2, OPC UA, Structured Text and MuJoCo matrix. [The patch](patch.py) builds a new trajectory from the nominal configuration on every dispatch in a temporary copy. It checks all four pickup waypoints. It does not reset the plant, order journal, sensor schedule, timer or judge. The original locked code is deliberately intact.

## Paired results

The [original](../evidence/matrix.jsonl) and [corrected](matrix.jsonl) inventories each have 168 rows. Three A cases changed at each of 10, 20 and 50 ms. Only the final beam mask, verified part IDs and new delivery count changed. All actions and timestamps matched. The other 159 rows matched in full. The three cases are not nine independent trials.

| A case | Original final IDs | Corrected final IDs |
|---|---|---|
| `miss_silent` | none | 0 |
| `prior_miss` | 0 | 0 and 1 |
| `uncertain_miss` | none | 0 |

In `prior_miss`, part 0 was already there. The retry delivered one **new** part. At every scan period, A changed from 6 to 9 correct closes, 8 to 5 wrong closes and 91.8 to 137.8 correct closes per simulated slot-hour. The five remaining errors were two empty closures and three double deliveries. A now ties C in correct closes, with one more wrong close and one fewer help request. Neither passes the zero-error gate. No other policy or separate restart study changed. Neither film uses a retry after a displaced grasp.

## Verify

From the repository root, with Python alone for the first two commands:

```sh
shasum -a 256 -c formal/LOCK correction/LOCK
python3 -B -m correction.check
.venv/bin/python -B -m unittest correction.test_retry
```

The first regression test checks actual pickup waypoints and the physical outcome in two consecutive eight-second scripts. This shorter unit test is distinct from the full experiment. For exact re-execution use the archived `gw008:dev` image ID in `formal/IMAGE` and an unused suffix. The runner refuses another image rather than silently changing the environment. A rebuild from `stack/Dockerfile` may have a different digest; treat that as a new replication and record it separately.

```sh
sh correction/run.sh correction-repeat
cmp runs/correction-repeat/matrix.jsonl correction/matrix.jsonl
```

The recorded corrected run passed the terminal eight-corner cross-check and read back 1,101 adapter events from MCAP. The original release remains at [ee9322e](https://github.com/mpuig/gw-robotlab-exp-008/tree/ee9322e03ec0fe4f783fb9042c788b1b3ea2f65d). The dated report uses the corrected numbers. Reproduction of the original experiment still uses `formal/run.sh`.
