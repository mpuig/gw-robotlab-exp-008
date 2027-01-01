# EXP-008 · Paired decision matrix (January 1, 2027)

Question: when the first attempt goes silent, which evidence should authorize another pick or a closure? Designed diagnostic cases, not prevalence estimates, independent trials or a hardware safety test. Cases seen during development stay labeled as such. Freeze this plan, code, dependencies and current container ID before scoring. Fail on unexpected replies, missing ROS data or trace discrepancies. Preserve failed runs. No policy fitting on the matrix.

## Plant and clocks

One order, two initially stocked 40 g parts. Reset between cases only. Run MuJoCo at 500 Hz after settling. Two 8,400 ms slots. At slot start issue a pick or hold. Use the existing 8 s script (or hold), then hold the last targets for 400 ms. The second slot starts only if authorized to retry; otherwise idle to the same fixed endpoint. The first available input beam selects the pickup. The miss offsets the pickup by 50 mm in Y. The prior case uses a separate warm-up pick before t=0. Score only new IDs. Full containment including 0.1 mm tolerance must hold continuously for the final second. Verify the judge independently by projecting all eight corners at each step. Log geometric truth separately, never as a decision input.

Use a simulation-clock SoftPLC loop running the compiled IEC block on every scan at 10, 20 and 50 ms. ROS 2 transports the order and attempt IDs and plant commands/replies. OPC UA Submit durably inserts the worker key before actuation; Finish records motion completion only. Each silent outcome is injected at the application boundary, not by destroying packets. Query the real journal. The primary matrix uses virtual delays and batches the physics of an irrevocable slot; deliver only causally available samples to the block. No inference from host elapsed time. Worker/server, supervisor and executor process failures are tested separately.

A normal reply is visible 12 ms after motion ends. Timeout 8,100 ms from dispatch. Journal read available 24 ms after lookup, rounded up to the next scan. Two downward photoeyes sampled at 25 Hz with first sample at +6 ms, delivered 12 ms later. At a decision, use the most recent delivered reading, age at most 60 ms. The initial mask is latched at order start. No extra waiting for better evidence. Duplicate-free policy comparisons use the same simulated times, positions and perturbations. All second attempts use normal conditions.

## Policies

A trusts replies and retries a timeout once with a new worker key. B trusts replies and queries the same order on timeout: retry absent, close motion_done, escalate accepted. C adds a fresh single-occupied-slot check only on an uncertain acceptance. D requires one newly occupied slot without losing an old one on every closure, including normal replies. No policy gets the geometric judge. No second automatic retry after an uncertain acceptance.

## Fourteen cases per policy and period

1. control; 2. request_lost before Submit; 3. reply_lost after Finish; 4. unfinished (accepted without Finish or reply); 5. miss with normal completion; 6. miss_silent (miss with Finish and lost reply); 7. prior_miss (prior part, miss, unfinished); 8. absent (no final readings); 9. stale (last available capture 7,846 ms); 10. false_positive (miss, first bit stuck high after baseline); 11. late_sensor (additional 40 ms delivery latency); 12. slip (lost reply, +0.4 N world Y on the first part at 8,000–8,080 ms); 13. masked (good pickup, both bits forced low); 14. uncertain_miss (miss, unfinished). Slip amplitude was explored before freezing. The lateral force is artificial, not a measured disturbance.

## Scores

168 rows. Report each period separately; 20 ms is the primary illustration. Per policy count exactly one, zero, two new verified parts; correct closures, incorrect closures, requests for help including successful deliveries withheld. Record the final decision time and time from the first timeout, including help. Rate = correct closures / (14 × 16.8 s) × 3,600, a simulation-slot equivalent excluding reset, warm-up and operator time, not production capacity. Compare the same cases and vary scan period without choosing a winner from pooled totals. Preserve counterexamples. For an automatic replacement require zero incorrect closures in the matrix, then more correct closures than B without new duplicates. A failure rejects unattended use in this fixture.
