# EXP-008 · Development pilot only

One order, initially empty bin, two stocked pickup positions, no other writers.
An attempt takes an eight-second slot, even if its request is lost. A reply is
sent at the slot boundary. Allow one more slot before scoring. Both parts stay
in the same simulation throughout. All timestamps exclude initial settling.

Inject one first-attempt fault per trial: none, request lost before acceptance,
reply lost after recording motion completion, or loss of volatile worker state
after the motion but before recording completion. In the last case retain only
the acceptance record. This is a logical crash boundary, not a process restart.
Add a missing sensor observation at the last boundary as a separate control.

- A: issue a fresh attempt on timeout.
- B: query the worker journal by order ID. Retry absent orders, close recorded
  completions and escalate accepted orders with unknown outcomes.
- C: same as B, but reconcile an uncertain acceptance at rest using two bin
  beams. Close for one occupied slot and ask for help otherwise.

The worker always takes the first stocked input, using simulated input beams.
Record completion of the script, not geometric delivery. No rule can see the
judge. Score every part by full box containment for the final uninterrupted
second at 500 Hz (0.1 mm tolerance), independent of slot occupancy and replies.
Report physical count, logical closure and help separately. A closed order
with a count other than one is incorrect. Also challenge all three rules
with a missed grasp and an unlost motion reply. No production rates, network
timings or safety conclusions from this pilot. No ROS 2 or PLC claim.
