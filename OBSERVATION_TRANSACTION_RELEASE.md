# ScriptBot — Observation transaction hardening (2026-11-09)

This incremental release is based on `scriptbot_observation_reliability_20261109.zip`.
It is **not** a production certification, and it does not modify Roblox execution, Android, Discord button behavior, OpenRouter, the Node bridge, or any live services.

## Why

The previous OFF/ON recorder atomically saved each JSON file but did not lock the complete read → validate → update → save transaction. Concurrent Discord calls could overwrite phases, reuse a stale baseline, or lose trial history. It also trusted earlier stored phases too readily.

## Changes

- Serialize each feature's entire measurement transaction with a process-wide thread lock and a per-feature POSIX file lock (the Oracle Linux VPS uses POSIX). This prevents simultaneous bot processes from silently writing conflicting measurement states when they use the same data volume.
- Revalidate the entire saved phase sequence before appending: identity, Roblox server, chronological timestamps, interval limits, metric typing and numeric finiteness.
- Reject damaged data rather than deriving a misleading OFF/ON comparison.
- Add concurrency and corrupted-record regression tests.

The measurement remains observational, **not causal proof**, and still requires the user to activate the feature. Remote behavior, effects hidden from the client, and the separate Android/bridge modules remain unverified.

## Stage / deploy / rollback

1. Extract this ZIP to a separate staging directory (with the project at `scriptbot/`). Preserve `.env`, `.venv`, `data/`, and the working UGPhone installation.
2. Run `python deploy/apply_transaction_update.py plan --target /home/ubuntu/scriptbot` from the staged `scriptbot/` directory. If it reports different/newer hashes, **stop** and merge rather than force-installing.
3. Run `python -m pytest -q test_observation_transactions.py test_dynamic_outcomes.py test_production_observation_quality.py` in the staging environment.
4. When **all generations and observation tests are idle**, stop the Discord bot service, then run:
   `python deploy/apply_transaction_update.py apply --target /home/ubuntu/scriptbot --backup /home/ubuntu/scriptbot_transactions_backup_20261109 --confirm-idle`.
5. Compile and retest in the installed Python environment; restart the bot and verify logs. If necessary, stop it and run:
   `python deploy/apply_transaction_update.py rollback --target /home/ubuntu/scriptbot --backup /home/ubuntu/scriptbot_transactions_backup_20261109 --confirm-idle`.

A short-lived `.lock` file per tested feature is created under `data/outcome_observations/`. It contains no user data. Do not delete lock files while tests are running.

## Validation performed locally

- 232 available Python tests passed, including four new observation-transaction regressions.
- Python compilation passed.
- The full suite could not collect three test modules because `discord.py` and `lupa` are absent in the local environment. They were **not** counted as passes.
- No live VPS deployment, UGPhone tests, or actual gameplay effect tests were performed.

## Release acceptance still open

Real Discord interactions, repeated A→B→A game switches, bridge reconnects, 24-hour soak, verified API-key spending caps, and game-specific outcome evidence remain necessary before labeling this production-ready.
