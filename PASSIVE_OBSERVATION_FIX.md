# ScriptBot — Passive Observation Window Fix

## Failure addressed
General Utility was rejected with `no current-session remote call evidence` because the existing passive observer was only active during a brief context sweep, and earlier gameplay cannot be reconstructed retroactively.

## Change
- For General Utility requests, an explicit bounded observation period now occurs immediately before the spy is read and removed.
- Default `PASSIVE_OBSERVATION_SECONDS=20`; supported `0..60`. Zero disables the wait.
- Discord stage message invites the user to perform a **normal, non-destructive** example action in UGPhone while the observer is installed.
- No model API request is made if no compatible exact-session call signature is observed.
- This does not guarantee every remote can be seen. Roblox client/executor limitations and games with no observable calls can still produce insufficient evidence.
- No change to game switching, OpenRouter model/fallback settings, or static/live gates.

## Installation
This is a staged source update. Preserve production `.env`, `.venv` and `data/`; review deployed differences first. Replace `config.py`, `pipeline.py`, and optionally the regression test file from this package. Stop active generations before restarting `scriptbot.service`.

## Testing
10 focused fulfillment tests and 166 available Python unit tests passed; Python source compiled. Tests that require `discord.py` or `lupa` could not be collected here. No live UGPhone/Discord test has been run.

## How to use
1. Start a General Utility generation and wait for the Discord "Observing gameplay" message.
2. In UGPhone, normally perform the specific action of interest during this window. Avoid purchases, trades, and irreversible operations.
3. If the bot still says insufficient evidence, try a specific read-only request or inspect live bridge/executor observations; do not increase retries to bypass the gate.
