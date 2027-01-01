# Stream study — pre-score contract

Development examples, not estimates. Run both policies once on each fixed row,
in fresh worlds and databases. Each stream offers A, B, then a late duplicate
A. The upstream queue repeats the unacknowledged head after a supervisor dies.
No reset, refill, or repositioning within a stream. Two consumable inputs;
each motion uses the first occupied pickup, as in `cell.py`. The intended
assignment is A → block 0, B → block 1. Require two physical arrivals per bin,
not necessarily two valid completions.

- Control; SIGKILL the supervisor during A at motion tick 2000 or 2200;
  same two kills during B; delayed B status; stale and delayed B status.
- Check the two boundaries against actual finger contact and part height,
  not just commanded opening. On a kill, the accepted script runs through
  tick 4000 before a replacement reconnects. Verify SIGKILL, new process,
  same SQLite file, same plant. No executor, storage, or power failure.
- Plant and queue survive in one loopback asyncua server. The separate
  supervisor is the UA client. Dispatch issues a ticket and queues a script;
  normally the first status call drains the script before replying. Delay
  holds the B status response for 150 ms of wall time. In the stale row,
  return the saved A completion on that first B status instead, then drain B
  on the next RPC (after scoring a premature report, or before a fresh status).
  This is an application replay, not a malformed UA packet. No wall-clock SLA.
- Naive persists only the last completed ID, resubmits unfinished work, and
  trusts an uncorrelated done reply. Durable records per-ID pending intent
  with pre-motion output beams before submitting. On restart it queries the
  surviving executor by ID; never blindly redispatch. Require matching ID,
  ticket, done state and one new output beam with no loss. Retry a mismatched
  status once, otherwise request help. Persist terminal state before report.
  Neither policy sees geometry, contact, judge state or fault schedule.
- Independent score at each reported close: credit at most once per ID and
  part, only the assigned part newly verified during that ID's motion and
  still verified at report (full geometric containment for 500 ticks). No
  retroactive credit. Record invalid closes, missing credits, extra requests,
  misassigned arrivals, duplicate handling, help, reply mismatch and kills.
  Keep complete traces, including physical outcomes after early reports.

Freeze plan, code and dependencies by SHA-256 before scoring. Any necessary
amendment must be recorded. No tuning on scores.
