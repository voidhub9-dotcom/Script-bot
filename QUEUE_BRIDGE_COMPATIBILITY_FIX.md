# Queue bridge compatibility hotfix

## Why the previous release stopped

The lobby transition helper looked for MCP `execute` / `execute-file` exclusively, even though the deployed bridge may provide `get-data-by-code` instead. It also required Roblox's public game API to have returned a universe ID. Consequently the bot could report `execute bridge or verified universe missing` **before attempting any queue navigation**.

## Changes

- Uses `get-data-by-code` as an alternative to `execute` when the bridge's declared tool schema accepts a Lua `code` field. No undocumented tool names are fabricated.
- If public API resolution cannot provide the universe ID, obtains `game.PlaceId` and `game.GameId` from the selected live lobby client. The universe ID is adopted only if `game.PlaceId` exactly matches the requested place, not an arbitrary sibling.
- Separates errors for missing verified universe and missing code-execution support.
- Retains the existing bounded queue movement, stop conditions, and same-universe teleport validation.

## Deployment

Back up the currently deployed ScriptBot directory. Replace `pipeline.py` from this ZIP, retain your existing `.env`, restart the ScriptBot service in a maintenance window. No APK changes are required. If the bot then reports `no-confident-pad` or `ambiguous-pads`, that is a *different* navigation constraint, not this bridge issue.

## Verification

Locally tested on mock MCP bridges exposing only `get-data-by-code`. No live Oracle VPS / UGPhone test. Real queue navigation may still fail when multiple pads are ambiguous, character movement cannot reach them, the queue needs a button/prompt, or the bridge doesn't reattach after teleport.
