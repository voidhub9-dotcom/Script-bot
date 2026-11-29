# ScriptBot runtime-safety gate release (2026-11-09)

Base: `scriptbot_public_code_ideas_20261109.zip`.

## Added
- Static blocker `UNTHROTTLED_FRAME_REMOTE`: detects Heartbeat, RenderStepped and Stepped callbacks that send remotes directly or through a local helper without elapsed-time throttling.
- Static blocker `UNSAFE_REMOTE_LOOKUP`: rejects direct `game.ReplicatedStorage.Remotes.Name` indexing.
- Static blocker `TOGGLE_CONNECTION_LEAK`: rejects toggles that create connections without disconnecting them when turned off.
- Prompt requirements: measured cooldowns, safe lookups, clear runtime failures, and cleanup on disable.
- New regression tests: `tests/test_runtime_safety_gate.py`.

## Important scope / limits
- Static analysis is heuristic and can miss indirect callbacks or misclassify complex asynchronous code. It is not a Lua parser, a proof of runtime correctness, or a verification of the server-side result.
- Exact-path observed remote argument contracts remain mandatory. The attached diagnostic Lua **does not** automate money collection or opening a shop; those operations cannot responsibly be repaired from the supplied file alone.
- This package has not been deployed to the user's Oracle VPS or run on UGPhone.
- Some full-suite tests require `discord.py` and `lupa`, which are absent from the local test environment.

## Deployment
1. Back up your live ScriptBot directory and `.env` separately. Never overwrite secrets.
2. Unpack this ZIP in a staging directory, install its declared dependencies, run `python -m unittest discover -s tests`.
3. Compare configuration and infrastructure differences, then copy only reviewed changes and restart service during idle time.
4. Roll back to the backup if Discord startup or game discovery fails.
