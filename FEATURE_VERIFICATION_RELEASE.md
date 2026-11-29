# ScriptBot Feature Verification — 2026-11-08

## Scope

This release starts from the user's `scriptbot_20261108_1635.zip`. It **does not** replace or modify JoinKeeper, the companion Accessibility Service, the Roblox game-switch protocol, the MCP bridge, or OpenRouter credentials.

**Fundamental limit:** Generic arbitrary-game Luau scripts cannot be automatically guaranteed 100% functional just from a successful startup test. A read-only audit cannot exercise game-changing features or prove server-side acceptance. This version provides a strict, evidence-based quality gate, version-bound reports, and a straightforward path for manual behavior tests.

## Changes

- `feature_audit.py`: bounded, read-only Lua inspection and JSON evidence reports; does not fire remote calls or modify game state.
- `pipeline.py` records optional, time-bounded, read-only evidence of whether named remotes can be found in `ReplicatedStorage` (up to 16 names). This is **not** proof that any gameplay action works, and an unavailable probe never causes a false success or an infrastructure retry.
- `pipeline.py`: new feature-quality blockers run before live execution for both Generate and Fix/Update, with concrete diagnostics feeding existing repair retries. Re-verify checks saved-script static issues before executing it. Result includes version-bound audit data and honest `verification_level`.
- `discord_app.py`: `/audit` command checks the latest saved script in the channel without consuming AI credits; delivery card includes static control/blocker counts; an audit summary is posted after successful delivery. A `.audit.json` sidecar is saved next to the delivered `.lua` when exports succeed.
- Improved prompt requirements in `pipeline.py` to avoid incorrect unload lexical scope, broken success/value helpers, missing remote bindings, and simulated/placeholder features.
- `deploy/feature_report.py`: independent offline report CLI; use `--strict` for a nonzero exit when blockers are found.
- Regression tests verify correct detection and nonfalse-positive behavior on the user's supplied v9 Luau and synthetic controls.

## Defects identified in provided v9 script

The real v9 source (`place-85834455114754_v9.lua`) triggers these **known static blockers**, which the older gate missed:

- `safeInvoke` has incompatible `(ok, value)` return semantics.
- `unload()` accesses `win` before the local window declaration; the local is not in lexical scope.
- `Remotes.PlayAgainRequest` is referenced but never assigned.
- The Auto Sell control does not invoke a selling operation, and its callback contains a placeholder.
- The Redeem Code input advertises code redemption but only reports that the necessary remote is unknown.

An untracked `AncestryChanged` connection is also reported as a warning. These are **source-level findings**, not proof of any feature's behavior in Roblox.

## Offline usage

```bash
cd /home/ubuntu/scriptbot
.venv/bin/python deploy/feature_report.py /path/to/script.lua --strict
.venv/bin/python deploy/feature_report.py /path/to/script.lua --json /tmp/scriptbot-audit.json
bash deploy/selftest.sh
```

For a game channel that already contains a saved script, use `/audit` in Discord. This is read-only and does not join games, invoke Lua, or spend OpenRouter credits.

## Staged deployment

1. Back up the running source, `.env`, `data/`, the bridge, and existing APK files. Do not modify a running generation.
2. Stage the ZIP and compare `pipeline.py`, `discord_app.py`, and the new `feature_audit.py` against the deployed versions. Keep production changes that are newer than this upload.
3. Run the offline tests in staging, including `tests/test_feature_audit.py`.
4. Apply only the bot-source changes once the active run is idle. **Do not restart the Node bridge or Roblox/UGPhone; this change doesn't need them.**
5. Restart `scriptbot.service` using the existing managed service; verify its logs and `/audit` in a saved game channel.
6. Run a small controlled generation and verify (a) no unexpected static blockers, (b) UI loads, (c) JSON report saved, and (d) user manually tests any gameplay features that are important to them.
7. If new static checks incorrectly flag a valid pattern, roll back using the existing backed-up source and report the precise Lua pattern.

## Acceptance / verification levels

| Level | Meaning | Proven automatically? |
|---|---|---|
| Source audited | Common broken controls and scope errors checked | Yes, static heuristic |
| UI startup verified | Script launched, Snowy hook and GUI appear, console and soak clean | Yes, when MCP is healthy |
| Behavior verified | Individual controls actually caused their intended gameplay effects | **No**; requires controlled, explicit test evidence |

The bot must never claim `100% working` unless each required feature was demonstrated under the intended game, account permissions, and server state. Even then, game updates can break a previously working script. Never automatically fire bids, spend currency, sell inventory, or change game state merely to improve the verification score.

## Known limits

- Static parsing is deliberately conservative, not a complete Luau compiler or semantic proof.
- Feature labels and callback bodies can diverge; an implemented callback can still use wrong arguments or be denied by the game server.
- Game mechanics and remotes may change with updates.
- This update does not alter the Android APK or game switching, and live integration is not established by offline tests.
- Discord UI automation tests require `discord.py`; run them on VPS after installing `requirements.txt`.
