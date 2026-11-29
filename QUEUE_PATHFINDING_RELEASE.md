# Queue navigation pathfinding update — 2026-11-10

## Problem
Queue telemetry reported `attempts=3; reached=1; last horizontal distance=40 studs`. The client used straight-line `Humanoid:MoveTo` for each pad, so obstacles and stalled movement were not identified or recovered.

## Change
- Attempt a bounded Roblox `PathfindingService` route to each already-discovered public pad.
- Follow route waypoints; handle jump waypoints; fall back to ordinary MoveTo when a navigation mesh route is unavailable.
- Replan at most twice per pad when distance stops improving. Stop a stalled attempt rather than endlessly commanding a blocked destination.
- Extend per-pad approach window from 19 to 27 seconds (overall navigation deadline remains 125 seconds).
- Add `pathFailures`, `replans`, `stalls` telemetry; older diagnostic responses still parse.
- No invented remote calls or forced PlaceId teleport. The game/server decides matchmaking.

## Test status
29 queue-specific unit tests pass. The broader suite ran 262 tests with 3 import failures due to missing `discord.py`/`lupa` test dependencies; remaining tests passed. No live UGPhone or Oracle VPS test performed.

## Deployment
Back up the existing ScriptBot directory, extract the ZIP into a staging directory, retain your existing environment secrets, install dependencies from the project requirements, and deploy during idle time. Do not replace a running job. Restore the previous deployment on a regression.

## Limits
Pathfinding is best-effort: moving platforms, dynamic collision changes, queue UI controls, server relocation, and post-teleport MCP reattachment may still fail. A Roblox PlaceId change within the verified universe is still the only accepted transition success.
