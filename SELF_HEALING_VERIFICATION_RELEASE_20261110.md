# ScriptBot — Self-Healing Session Manager + Verification Gate

**Date:** 2026-11-10  
**Baseline:** `scriptbot_gameplay_diagnostics_20261110.zip`  
**Status:** offline-tested source upgrade. **Not live-verified with Roblox, UGPhone, Oracle VPS or Discord.**

## What changed

1. `session_supervisor.py`: persists a single selected-game supervisor state at `data/session_supervisor.json` with an atomic fsync + replace, including interrupted runs. Uses explicit `unknown`, `healthy`, `degraded`, `recovering`, `interrupted` and `quarantined` states. It does **not** store keys, script bodies, or raw bridge responses.
2. `pipeline.py`: binds the **startup smoke test** to a pre- and post-test client-reported Roblox `PlaceId`, universe `GameId`, and `JobId`, plus the SHA-256 of the exact Lua source. If the game changes between execution and the end of the test, the result fails closed. An unavailable JobId blocks execution rather than guessing. A replay of an uncertain interrupted execution requires explicit operator acknowledgement.
3. Preflight connectivity recovery: after a transient failure, retry at most `SESSION_RECOVERY_ATTEMPTS` fresh, read-only bridge checks with short exponential backoff and a persisted cooldown. No gameplay script, teleport, remote action or other non-idempotent command is automatically replayed. Missing bridge tool contracts and open circuit-breakers remain hard failures.
4. Existing 15-second game-presence heartbeat records weak evidence only. Three missed observations (configurable) degrade the supervisor, **never** establish a game as working.
5. `gameplay_verification.py`: deterministic evidence labels distinguish startup verification, reported human pass/fail, and read-only OFF/ON associations. No `behavior_verified` claim is emitted without authenticated game-specific telemetry. The `/featurediagnose` command shows the current evidence level.
6. `/sessionhealth`: manager/owner-only snapshot. `/sessionreset ACKNOWLEDGE_UNKNOWN_OUTCOME`: manager/owner-only manual unblock when all ScriptBot runs are idle. A reset doesn't resume a script or verify it; the next check must re-establish identity.

## What this does NOT do

- It cannot automatically detect or repair all crashes inside Roblox or restore a closed UGPhone app without additional Android/bridge source and authority to launch it.
- It does **not** prove gameplay feature behavior or server acceptance. Read-only stats, client-reported JobId, matching names, UI and console startup checks are not cryptographic proof. An instrumented server you control would be needed for that, with authenticated outcome evidence and controlled stimuli.
- It does not make the third-party Roblox executor safe to run arbitrary untrusted generated code. Review the Lua and use a client/game you are authorized to test.
- It is not a multi-instance distributed lock; run exactly one ScriptBot worker and confirm your systemd service prevents duplicate launches. If multiple instances can be active, add a database-backed lease or process lock before production.
- It does not change the existing Lua queue logic, Android APK source, bridge, Cloudflare tunnel or service definitions.

## Deployment (staged, not live)

1. Back up your running installation. Preserve **all** of `.env`, `.venv`, `data/`, installed APK, bridge and tunnel, and avoid re-extracting the full ZIP over the production tree.
2. Unzip this release into a **new staging directory**. Confirm it is derived from the 2026-11-10 gameplay-diagnostics baseline. If you updated your VPS meanwhile, first merge the newer changes and redo the tests. Never override a conflicting target.
3. Review `REVIEW_DIFF.patch`. Run `python3 -m compileall -q .` and the staged test suite in a separate virtual environment. The provided `release_ops.py` manifest should reject any mismatch to the target baseline.
4. While idle, run `python3 release_ops.py plan --target /actual/scriptbot/path`; compare hashes and run the existing guarded `deploy/deploy_release.sh` procedure. **Review the diff, backup target and service identity first.** The deploy script does not install an APK or a Node bridge.
5. Ensure you have one ScriptBot process and a persistent writable `DATA_DIR`, where `session_supervisor.json` will be created. Check `/sessionhealth` and a previously working harmless script. Simulate a bridge disconnection and an app restart. A failed/unknown execution must remain blocked until reviewed and explicitly reset.
6. After rolling out, check the same known-good game queue transition, selected-game switching, non-game executor rejection, Stop/cancel flow, and an exact-script startup verification. Do not turn on autonomous feature actions until your live acceptance checklist is complete.

### Configuration (optional; defaults are enabled)

```dotenv
SESSION_SUPERVISOR_ENABLED=1
SESSION_RECOVERY_THRESHOLD=3
SESSION_RECOVERY_COOLDOWN=60
SESSION_RECOVERY_ATTEMPTS=2
```

`SESSION_SUPERVISOR_ENABLED=0` disables the new gate and should be treated as a **diagnostic rollback only**, not production readiness. Do not use it to bypass a known unknown-outcome state. `/sessionreset ACKNOWLEDGE_UNKNOWN_OUTCOME` is an explicit operator acknowledgement, never an automatic retry.

## Offline tests

- `tests/` suite split into four non-overlapping offline batches due to an unrelated long-running test hang: **391 passed** before final targeted edits.
- Post-patch targeted test group: **89 passed**, then newly expanded supervisor acceptance tests: **13 passed**.
- Six top-level offline test files: **41 passed**.
- Four test modules require unavailable `discord.py` or `lupa` runtime integrations, so those were not collected in this environment. Live provider/network probes (`test_llm.py`, `test_mcp.py`, `test_verify.py`) were not executed.
- Offline tests simulate bridge and Roblox states; **they are not live Roblox verification**.

## Quick operator commands

`/sessionhealth` → read current target, missing heartbeats, recovery state, and last exact-script startup outcome.  
`/featurediagnose 3` → inspect source/runtime diagnostic evidence for feature 3, not a guarantee.  
`/sessionreset ACKNOWLEDGE_UNKNOWN_OUTCOME` → manually clear a quarantined/interrupted session after checking for partially executed game code.
