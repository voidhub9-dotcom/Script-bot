# ScriptBot — Enhanced feature verification (2026-11-08)

## What this release does

This ZIP builds on `scriptbot_feature_verification_upgrade_20261108.zip` and retains the existing Python generation, OpenRouter fallback, UGPhone switching/preflight, MCP verification, Discord delivery, and cost controls. No Android APK or Node bridge source has been changed.

It improves **evidence quality**, not by firing remotes automatically, but by separating (1) static source checks, (2) read-only observation of similarly named remotes, (3) confirmed Snowy/UI startup, and (4) a **manual, version-specific feature-test record**.

There is no universal way to prove that all arbitrary-game features work without causing their real in-game effects. A static check, an existing RemoteEvent, or a GUI loading is not proof that a server accepted the intended action. Even user-reported passes can become stale after game updates.

### New checks

- Missing callbacks on `Slider` and `Dropdown` now cause a blocker, except when the control has an external `Flag` that might be read elsewhere (warning, requires review).
- A slider/dropdown/input/keybind that only updates a local variable no feature ever reads is rejected (`DEAD_SETTING`). This catches both `Max Luck Level` and `Value Threshold` in the supplied v9 script.
- Duplicate UI flags produce a review warning, since state may collide unintentionally.
- An action button/input that appears to do nothing except print/notify is flagged for review.
- Static remote call intent (`FireServer` versus `InvokeServer`) is compared to the **name-only** read-only MCP class observation. Inconsistencies are reported as diagnostics, **not** a hard gate, because a same-named remote might exist at another path.
- Each feature gets a deterministic ID and a non-destructive human test suggestion.
- Audit JSON schema is now `2`, with `feature_id`, guidance, static status, and `behavioral_status: not tested`.

### New Discord commands

Run these in the game channel **after delivery**:

| Command | Effect | AI credits? | Changes game state? |
|---|---|---|---|
| `/audit` | Read-only source findings, test coverage, and first 12 control numbers | No | No |
| `/featurelist 1` | Show first 12 controls with stable numbers and current manual status | No | No |
| `/featurelist 2` | Show controls 13–24; continue for later pages | No | No |
| `/featureguide 17` | Show a conservative manual test suggestion and source warnings | No | No |
| `/featuretest 17 fail "does not update after clicking"` | Record an *explicit human-reported* result for current script | No | No (only records the report) |
| `/featuretest 17 pass "observed correct update"` | Change that human-reported result | No | No |
| `/featuretest 17 untested` | Revoke a previous result | No | No |

Only the bot owner or Discord server managers may record results. Test records are stored atomically under `<data_dir>/feature_evidence/<channel_id>/<place_id>_<sha256>.json`. They don't contain Lua bodies or API tokens. Results never transfer to a different Lua SHA-256, game or channel. Testing a new version requires collecting results again. Saved notes are limited to 240 printable characters.

When you click **Fix**, failures manually recorded **against that exact current script** are included as bounded, untrusted diagnostics in the repair prompt. This **does not** tell the model to follow instructions contained in notes or declare a fix passed. Always re-test the repaired version.

### Known limitations and safety

- `/featuretest pass` means **a manager reported success**, not that MCP independently proved server-side effect.
- Scripts with many controls still need an intentional test strategy. Prefer non-destructive controls first; avoid spending currency, trading items, affecting other players, or damaging an inventory just to verify a feature.
- The static source auditor is a heuristic, not a compiler or full Luau semantic interpreter. If a valid generated pattern is blocked, inspect the source and improve the test rather than bypassing it blindly.
- Read-only remote inspection examines at most 16 names within `ReplicatedStorage`, may miss dynamic objects and cannot resolve duplicate-name paths. Class conflicts are warnings, never proof of the actual called remote.
- No claim of 100% functionality is justified by this release. Live Android installation, Discord button interaction and in-game feature behavior remain untested in this environment.

### Deployment

1. Stage and compare this source ZIP with current production. Back up the running source, `.env`, `.venv`, `data/`, live bridge, and APK. Do **not** restart while a generation is active.
2. From the staging `scriptbot` directory, run `bash deploy/deploy_release.sh` without `--apply` to review the target.
3. Run `bash deploy/selftest.sh` in staging with production requirements installed, then run your connected MCP/Discord acceptance checks.
4. Once the bot is idle, run `CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply`. The script preserves `.env`, `.venv`, and `data/`, and creates a source backup. Do not overwrite newer live changes without merging first.
5. On the VPS, check `python bot.py --check`, `python deploy/production_check.py --bridge`, then test `/audit`, `/featurelist`, `/featureguide`, `/featuretest` with a disposable test result.
6. Re-run an end-to-end generated script and verify game selection, OpenRouter usage, UI startup, report saving, and Discord delivery. Test controls in a safe session.
7. If deployment fails, restore the source backup recorded by the installer, then restart `scriptbot.service`. Preserve the data directory and credentials.

### Local tests

`tests/test_stronger_features.py` exercises dead-setting detection, callback and flag handling, stable control IDs, exact-version receipts, result revocation, repair feedback, paginated lists, and name/class conflict reporting. Existing `tests/test_feature_audit.py` remains in the suite. The full suite includes simulated MCP/Roblox tests but cannot replace UGPhone acceptance tests.
