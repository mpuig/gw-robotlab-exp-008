# Reproduce EXP-008

Use a fresh checkout. See [README](README.md) for Python 3.12 and the initial four development pilots, including `sh stack/bench.sh build` for the `gw008:dev` base image. Recorded system: macOS arm64, Docker Desktop Linux arm64. Builds use public registries and apt. Run only on an isolated development host. No hardware connections. Fault injection kills only test children. Do not expose the anonymous local OPC UA endpoints.

## Read-only checks (standard library, no simulator)

```sh
shasum -a 256 -c SHA256SUMS
shasum -a 256 -c formal/LOCK
shasum -a 256 -c formal/BOUNDARY.sha256
shasum -a 256 -c stream/FROZEN.sha256
python3 -B formal/check.py
```

The checker verifies the 168 keys, lookup and retry branches, scan rounding, delivered reading age and rule outcomes. It computes counts and timing from the exported records. The original per-step eight-corner and MCAP checks require a simulation run. The image ID in `formal/IMAGE` identifies the local build, not a registry reference. Rebuilds need not have the same image ID. All output paths below must be new.

## Corrected cyclic comparison

After building the original image, follow [the correction instructions](correction/README.md). Use `python3 -B -m correction.check` to compare both saved matrices. The original checker above intentionally reads the original matrix only.

## Original cyclic comparison

```sh
sh stack/bench.sh build
sh formal/run.sh replication
cmp runs/replication/matrix.jsonl evidence/matrix.jsonl
```

The locked runner accepts only a new directory. Do not use an existing archive. The simulation requires no network outside Docker. The output includes a fresh database, final part IDs per run, decoded decision histories and an MCAP with the adapter's case events and sensor samples. Each `slot` includes pre-fault samples as `[capture_ms_relative_to_slot, beam_mask]`; each action lists the post-injection reading available to the PLC, with absolute simulated timestamps. In the mask, bits 0 and 1 correspond to the first and second output slots. `response` and `act` are defined in [policy.st](formal/policy.st). The journal key for a new attempt under A differs from the logical order ID. Do not compare bag timestamps across hosts. Compare decoded JSON and check the final `1101 MCAP events verified` line. On Linux, rclpy can report `ExternalShutdownException` in the idle plant when the parent terminates it after readback; failures before the verified event count are not a completed run.

The first compilation failed before any trial: `Action` was a reserved IEC keyword. Renamed that output to `Command` in the ST and C bridge, then locked again before running. No case or decision rule changed. Final lock digest `52a36f01e8f451ee6e1addb7bfc42a0309f4a0de6d17ac08e31f3a42c20c76bf`.

## Separate restart checks

Follow [stream/README.md](stream/README.md) and [integration/README.md](integration/README.md) for the two-order queues and real executor interruption. The executor instructions also describe the MCAP topics and local Foxglove layout. The `runs/` entry in the integration-specific checksums refers to the original private bag, not a distributed artifact.

For the extra supervisor boundary, after installing `transport/requirements.txt` in `transport/.venv` as in the README:

```sh
transport/.venv/bin/python -B -m formal.pre_record runs/stream-ready-repeat
```

Compare credits in the four records to [pre-record.jsonl](evidence/pre-record.jsonl); process IDs change. Keep this follow-up separate from the seven original streams per strategy. No runs, databases, private environments or Docker images belong in version control.
