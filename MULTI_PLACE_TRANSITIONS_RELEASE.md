# ScriptBot: Roblox lobby → queue → gameplay place handling

This version builds on `scriptbot_runtime_safety_gate_20261109.zip`.

## What changed

- `_select_client` prefers the requested PlaceId but also checks a bounded set of currently connected clients when a verified Roblox universe ID is available. A sibling client is accepted **only** after its live `game.GameId` matches the selected universe.
- `_live_identity` gets the selected executor's *actual* `game.PlaceId` and `game.GameId`, using a tagged read-only bridge response and ignoring unrelated numbers in MCP headers.
- `_adopt_live_place` changes the in-memory game reference to the actual place after a queue teleport, so inventory collection, remote evidence and generation target the gameplay place instead of the start/lobby place.
- The feature picker warns when the live scan appears to contain lobby/queue infrastructure. It asks the user to join the Play/queue pad, wait for Roblox to move places and scan again.
- `client_name` has a verified-live fallback when an MCP client-list label lags behind an actual teleport.
- Added six tests for same-universe migration, cross-universe rejection, missing universe identity, sibling client selection and lobby hints.

## Expected workflow

1. Select the game's public start-place URL or place ID in Discord.
2. If still in the lobby, ScriptBot explains the scan is of **lobby objects**, not gameplay features.
3. Enter the game's normal queue/Play pad on UGPhone and let Roblox teleport to the gameplay place. Keep the MCP connector running; depending on executor behavior, it may need reconnection or auto-start by the installed companion.
4. Click Generate again. ScriptBot can now discover a **different PlaceId** in the **same universe** and scan the actual gameplay objects.
5. Feature proposals remain unverified until live observed evidence supports implementation.

## Not implemented / limitations

- This does not bypass a queue, force a teleport, automatically interact with PLAY pads or guarantee the executor survives/reinjects after Roblox teleportation.
- Game universe membership is trusted only when the current executor reports a GameId matching the selected game's known universe. If the upstream game lookup fails to provide a universe ID, ScriptBot will not guess a sibling place.
- Lobby detection uses conservative visible object-name hints and may miss games with nonstandard queue layouts.
- User must rerun discovery after teleport; this package does not maintain a background watcher across disconnected Android sessions.
- No live tests have been run against the user's Oracle VPS, UGPhone or Sweep The Moon.

## Deployment

Back up your existing `scriptbot/` and environment file. Stop the bot service, update the Python application files from this archive (preserving `.env`, user data and local configuration), install existing project requirements, run `python -m unittest tests.test_multi_place_transition tests.test_core`, then restart the bot service. Test an ordinary one-place game and then a multi-place game. Roll back to the previous archive if MCP client selection regresses.

## Testing

- `python -m unittest tests.test_multi_place_transition tests.test_core`: 15 passing
- `python -m unittest discover -s tests -q`: 218 tests executed, 215 passing, 3 import errors due to missing `discord.py` and/or `lupa` in this environment
- Source compilation: passed
