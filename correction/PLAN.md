# January 1, 2027 · Correct a one-attempt fault

Keep the original 168 rows and original sources. EXP-023 found a discrepancy between the planned one-attempt offset and its implementation. Native trajectory replays already suggest three changed A rows per scan period. This is a correction, not independent discovery or a new holdout.

Run all 168 cases using the same Docker image, simulation, ROS 2 transport, OPC UA server, IEC block, controller clocks, input sequence and scoring as formal/PLAN.md. In a disposable source copy only, reconstruct the wide Scripted trajectory before every dispatch. Keep the physical state and order journal. Assert every pickup waypoint uses −170 mm only on the injected miss and −120 mm otherwise. No other treatment changes. Require the original checker, corner checks and MCAP readback. Pair results by case, rule and period; inspect all differences including beam values and decisions. Keep unexpected outcomes and report failures. Never overwrite a run.
