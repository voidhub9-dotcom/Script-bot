# ScriptBot controlled feature outcome observations (2026-11-09)

This release adds a **read-only, opt-in, two-phase feature measurement**, without changing automatic generation, Android game switching, remote invocation or existing `.lua` delivery behavior.

## Operators

In a game channel with saved Lua, select that exact game and wait until `/phone` says connected. Then:

1. `/featurelist 1` to find the control number.
2. `/featurebefore 3` to capture a baseline of numeric/boolean `leaderstats` values.
3. **Manually** activate the selected control in Roblox, if doing so is safe.
4. `/featureafter 3` within 5 minutes to capture another read-only sample.
5. Record an actual observed functional result using `/featuretest 3 pass|fail` only if you personally verified the intended effect.

The command compares up to 16 metrics from one exact Roblox place and server job. It rejects stale baselines, changed game selection, wrong-place executors, invalid bridge replies and changed script hashes. Never interpret a changed value as proof a particular UI control caused it; background gameplay can change the same stat. No change in monitored metrics does not prove failure: many features affect other state not visible in `leaderstats`.

**No automatic gameplay triggering:** No purchases, sells, bids, trades, teleportation, remote invocations, or arbitrary gameplay actions are issued by these commands. They are observations only. The bridge is asked to execute a bounded read-only Lua inspection snippet on the connected client; it may be unavailable depending on your executor. Only numeric/boolean stats are retained. Results are stored under `data/outcome_observations/` and bound to script SHA-256, place, channel, server job and UI control ID. No API credits are required.

## Deployment

This is a source candidate, **not live validated on UGPhone**. Stage it, compare it against the running VPS tree, back up first, and preserve `.env`, `.venv`, `data/`, the Android installation and the Node bridge. Do not restart while an active generation is running. After deployment, run the targeted test suite and exercise the commands on a harmless control with clear before/after conditions. Roll back the previous source backup if the Discord commands fail.

## Explicit limits

- These checks **do not** discover every remote; the existing client inventory is still bounded and can be incomplete.
- The behavior of server-only logic cannot be extracted or automatically proven from the client.
- A monitored stat delta is **observed correlation**, not proof of a working feature.
- Many features need game-specific expected outcomes and authorized, controlled testing; the pipeline must not claim 100% behavioral verification.
