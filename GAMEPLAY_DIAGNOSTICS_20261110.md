# ScriptBot Gameplay Diagnostics — 2026-11-10

## Scope

Built on **scriptbot_live_20261110_1355(1).zip**. Source-only, offline-tested patch.
The working lobby-to-gameplay navigation, game switching, automatic queue Lua,
UGPhone/Android APK, Cloudflare tunnel, and bridge source have **not been rewritten**.
The only queue change is a defensive guard around optional universe-mapping
persistence, so minimal test Pipelines can finish successfully.

This release closes part of the *diagnostic and repair* gap: it makes read-only,
feature-specific measurements useful for identifying a candidate that deserves
repair. It **does not and cannot universally prove arbitrary gameplay effects**.
A GUI loading, matching remote names, observed remote argument types, and a
change in player statistics still do not demonstrate server acceptance or
causality. No undocumented remote calls are fired automatically.

## What's new

- `/featurediagnose <number>`: owner/server manager-only, displays known
  static issues, version-bound human report, repeated OFF/ON comparisons,
  name-linked observed metric diagnostics, and uncertainty. Does not activate
  the game feature and consumes no LLM tokens.
- **Fix** now includes a bounded *additional* section with repeatable zero-effect
  or inconsistent read-only OFF/ON evidence, if that exact saved Lua/version
  has at least two comparable trials in one Roblox server. It supplies repair
  hypotheses only, never assertions that the feature is broken.
- Each newly completed four-stage trial has a random `trial_id` to prevent an
  accidentally duplicated result from being counted as two independent trials.
  Legacy reports without IDs remain readable for backward compatibility.
- Repeated boolean OFF/ON transitions can now be summarized. Numeric metric
  measurements are still evaluated by OFF-versus-ON rate differences.
- CamelCase statistic names (for example `HealthShown`) are tokenized for
  better feature-to-metric *candidate* matching; naming is not proof.
- Queue adoption stores the confirmed universe mapping only if the Pipeline has
  an initialized configured `data_dir`; the live universe identity check is
  unchanged and remains authoritative.

## Recommended workflow in a game channel

1. `/featurelist 1` to find the control number in the saved Lua version.
2. `/featureplan 3` to inspect metric candidates (if relevant).
3. With the control OFF, run `/featureoffstart 3` and after at least 5 seconds
   `/featureoffend 3`. Turn the control ON **yourself**, then run
   `/featureonstart 3` and at least 5 seconds later `/featureonend 3`.
4. Repeat the OFF/ON test under comparable, safe, non-destructive conditions;
   run `/featuretrials 3` and `/featurediagnose 3`.
5. If the feature really fails in gameplay, use `/featuretest 3 fail <notes>`;
   then press **Fix**. The repair prompt includes both human notes and relevant
   read-only discrepancies. The next Lua revision needs to be tested again.

Never use the measurement flow to automatically purchase, trade, sell, or
modify another player's state. The bot records read-only metrics and awaits
explicit user action for gameplay test stimuli.

## Testing in this environment

- `python -m compileall -q .`: **passed**.
- 380 offline tests in `tests/`: **passed**, split into two batches to avoid
  long-running integrated test processes.
- 41 top-level offline tests: **passed**.
- 4 modules could not be collected because `discord.py` or `lupa` is absent:
  `tests/test_dashboard.py`, `tests/test_picker_auth.py`,
  `tests/test_review_regressions.py`, `tests/test_ui.py`.
- 3 live/integration scripts (`tests/test_llm.py`, `tests/test_mcp.py`,
  `tests/test_verify.py`) were excluded from offline execution. No actual
  Roblox executor, live game, Android app, or OpenRouter account was available.
- The new regression tests cover source/version isolation, human-failure
  priority, unrelated metric rejection, repeated zero/positive readings,
  boolean state changes, and duplicate-trial-ID rejection.

## Safe deployment on Oracle Linux

Do **not** replace live `.env`, `.venv`, `data/`, APK or bridge with ZIP contents.
Do not restart during an active generation. Back up the live source first.

```bash
# Extract the release into a new staging folder, not over the running bot.
mkdir -p ~/scriptbot-stage
unzip -q scriptbot_gameplay_diagnostics_20261110.zip -d ~/scriptbot-stage
cd ~/scriptbot-stage
python3 -m compileall -q .
python3 -m pytest -q tests/test_feature_diagnostics.py tests/test_auto_queue.py
bash deploy/deploy_release.sh  # dry-run, review target/diff first
```

Then follow the existing `ROLLOUT_AND_ROLLBACK.md` and release script,
including `CONFIRM_IDLE=YES ... --apply` **only after reviewing** the changes
and ensuring the live environment can run the tests and the bot is idle.
Verify `/featurediagnose`, `/featuretrials`, a safe feature's actual behavior,
and the known queue-to-gameplay transition in your connected environment.

## Modified/new project files

- `feature_diagnostics.py` (new)
- `tests/test_feature_diagnostics.py` (new)
- `feature_test_plans.py` (matching, duplicate trial IDs, boolean comparisons)
- `dynamic_outcomes.py` (unique trial IDs)
- `discord_app.py` (new command, repair context, boolean report)
- `pipeline.py` (queue test compatibility)
- `README.md` (usage pointer)

Source packaging removes `.bak*`, `.pre1143sync`, `__pycache__`, `.pytest_cache`,
`data/` (temporary test state), `review_results/` and other local artifacts. All other current baseline files are preserved.
