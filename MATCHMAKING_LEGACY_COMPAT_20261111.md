# Matchmaking legacy compatibility (2026-11-11)

**Finding:** Original `scriptbot_live_20261110_1355(1).zip` wrote `SBQueueAllowLocalSnap=true` before the queue attempt. The Queue Activation Investigation release switched the default to false. Later positioning fixes did not restore that behavior. This is a confirmed code regression, but **not yet proven** to be why the game has stopped matchmaking.

**Change:** Restore the old bounded client-local pad repositioning *as the default*, while keeping the new pad-footprint validation and server identity confirmation. Set `AUTO_QUEUE_ALLOW_LOCAL_SNAP=0` to disable legacy compatibility again. If your `.env` already explicitly sets this variable to `0`, change it to `1` for the controlled comparison. Restart the Python bot to reload configuration.

**Constraints:** This does not force the Roblox server to accept movement, does not fire guessed remotes, does not bypass queue prerequisites, and cannot guarantee teleportation. It changes Python config and queue setup only; the node bridge and Android client are unchanged.

**Test:** After installation run `.venv/bin/python bot.py --check`; `.venv/bin/python production_readiness.py --live`; then test the SAME public queue from the SAME lobby with the same game state. Compare reported `snaps`, pad geometry, queue confirmation and observed PlaceId. Roll back if no improvement. Do not repeatedly retry an unknown action.

**Install:** Stop bot and back up project. Extract the patch into an independent directory. `python3 apply_patch.py --target /path/to/ScriptBot` performs dry run; append `--apply` only after hashes match. The installer refuses mismatched or already-modified files and backs up changed files. Preserve `.env`, `.venv` and `data`.
