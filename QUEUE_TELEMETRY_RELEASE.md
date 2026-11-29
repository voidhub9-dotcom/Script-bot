# Queue Telemetry Patch — 2026-11-10

Based on Qwen-Assisted Auto Queue release. Fixes the opaque `Auto queue ended without teleport: timeout` report by recording last client-visible movement/queue state.

## Changes
- `auto_queue.py`: records chosen pad name, pad attempts, confirmed pad arrivals, last horizontal distance, visible queue-selection button counts, attempts to select a button, and elapsed time. A bounded, parsed `SB_QUEUE_DIAG:` reply supplies a precise failure classification.
- `pipeline.py`: fetches diagnostic telemetry after timeout or another terminal queue state; does not consider arrival/click proof of a server teleport. Preserves same-universe validation.
- `tests/test_queue_telemetry.py`: 5 regression tests.

No general remote invocation, remote argument guessing, arbitrary Lua execution by Qwen, or forced teleport was added. Normal `Humanoid:MoveTo` queue approach and existing verified teleport checks are unchanged.

## Deployment
Back up the current source. Replace `auto_queue.py` and `pipeline.py` from this package (or deploy the full clean archive with existing `.env` maintained). Restart ScriptBot only when idle. Run Generate from the lobby; include the detailed queue diagnostics from the Discord response when troubleshooting.

## Limitations
This adds observable reasons to failed queue attempts but does not implement every game's queue protocol. The client may not expose a click method, match may require player count or party selection, and the game may not use a normal BasePart/Touched mechanism. Live UGPhone, bridge, and Discord behavior were not tested here.
