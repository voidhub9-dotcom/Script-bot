# ScriptBot — Observation reliability release

Source baseline: `scriptbot_autonomous_verification_20261109.zip`.
This patch **is not** a production certification. It changes reporting for repeated manual OFF/ON measurements, **not** Roblox automation or game switching.

## What changed

- Same natural background income in both phases is reported as `observed_no_material_difference` rather than an implied repeatable improvement.
- Contradictory repeated trials are reported as `mixed_observations`, not a consistent effect.
- The report checks matching place, script hash, feature ID and server JobId and rejects malformed history and non-finite rate differences.
- A consistent difference remains an **observation**, never verification of causality or feature correctness.
- Eight regression cases exercise no difference, positive/negative/mixed observations, malformed histories, server changes and misleading claimed verification.

## Safe staged installation

Do **not** run the older `deploy/deploy_release.sh` for this incremental patch. It targets a historical patch manifest, not this update.

1. Unpack the new ZIP into a **separate** staging directory on the VPS. Do not replace your `.env`, `.venv`, `data/`, Bridge or Android installation.
2. Run `python deploy/apply_observation_update.py plan --target /home/ubuntu/scriptbot` from the staged project. It must report only expected files. If hashes differ, **stop** and merge with the newer live source instead of forcing deployment.
3. Use the existing Python environment for `python -m pytest -q test_production_observation_quality.py test_autonomous_verification.py test_dynamic_outcomes.py tests/test_game_switch.py` before installation.
4. Ensure ScriptBot has **no active generation**, stop `scriptbot.service`, then run `python deploy/apply_observation_update.py apply --target /home/ubuntu/scriptbot --backup /home/ubuntu/scriptbot_obs_backup_DATE --confirm-idle`.
5. Compile Python, run the relevant tests from the **installed** directory, then start the bot and check logs. If startup fails, stop service and use `python deploy/apply_observation_update.py rollback --target /home/ubuntu/scriptbot --backup /home/ubuntu/scriptbot_obs_backup_DATE --confirm-idle`, then start the previous service.

This installer intentionally **does not** stop/start services itself and does not modify secrets, runtime data, the Android app, or the MCP bridge. Rollback must be performed on an idle service.

## Measured local results

- New tests and selected generation/intelligence checks pass.
- Broader Python suite: 194 passed, excluding Discord and Lua-simulator tests because `discord.py` and `lupa` were absent in the local environment.
- No live Discord/UGPhone tests, no deployment, and no actual verification of game mechanics performed.

## Production acceptance still required

- Confirm full Discord bot and Lua-simulator tests in a staging venv with `requirements-tested.txt`.
- Confirm at least 20 automatic switching cycles across different games, including interrupted/restarted runs.
- Verify OpenRouter key-level spending cap and service restart/rollback.
- Perform controlled feature-by-feature checks with real expected outcomes and no unauthorized/destructive actions.
- Complete supervised soak testing and record failures. These checks cannot be replaced by an offline test count.
