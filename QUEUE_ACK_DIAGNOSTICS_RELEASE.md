# Queue acknowledgment and bridge state diagnostics

## Why this release exists
The queue launcher previously returned "no acknowledgment" if the bridge didn't expose a recognizable Luau return string. A reply with no readable result is not proof that a character moved, and a status polling call can run in a different executor environment.

## Changes
- Prefer the bridge's `get-data-by-code` tool for short execution probes and queue navigation; avoid interpreting `execute-file` as accepting Luau source when it may only accept a path.
- Check that Luau code can return a short marker and that a marker stored in `getgenv()` can be retrieved in a second invocation for the active place.
- Decode the connector's serialized string-value envelope and reject echoed source text as acknowledgment.
- Report *bridge probe failed*, *bridge state unavailable*, or *queue returned no status* instead of a generic acknowledgment failure.
- Keep the previous same-universe check, bounded navigation, safe no-remote movement, and post-teleport verification.

## Deploy safely
1. Back up the current ScriptBot source directory and `.env` on the Oracle VPS.
2. Update the Python files and tests from this package (preserve the VPS `.env`).
3. Check systemd logs and run the bot's existing deployment preflight before using Generate.
4. If the new picker returns `bridge probe failed`, inspect the actual returned tool response/connector logs; if it returns `bridge state unavailable`, the bridge may isolate `getgenv()` environments across calls.
5. A successful probe only confirms execution/state round-trip. It does not prove Play-pad navigation or successful teleport. Real UGPhone testing is necessary.

## Validation
Focused queue tests pass. The broad available run executed 231 tests; three modules did not import because `discord` or `lupa` is absent in this local environment. No live VPS/UGPhone test was performed.
