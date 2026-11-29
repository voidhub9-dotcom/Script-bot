# ScriptBot — Directed Discovery & Repeatable Test Plans

Source baseline: `scriptbot_dynamic_outcomes_20261109.zip`. This is a **controlled test release**, not a live production certification.

## What changed

- `targeted_discovery.py` performs an additional **read-only, feature-directed** Roblox object inventory when a generation/revision has a meaningful feature request. A distinct nonce and same-server JobId are required. The scan traverses up to 3,500 client-visible nodes to depth 10 or approximately 0.16s Lua CPU, stops after 32 matching objects, returns four short records per page, and has a 13s total Python deadline. This does not extract server-only source, establish remote semantics, or guarantee complete discovery.
- `pipeline.py` optionally merges targeted findings with the normal inventory **for the current run**, prioritizing observed remotes while preserving the 64-record evidence limit. A failed scan does not fail or overwrite existing generation functionality. A successful targeted scan always marks combined coverage incomplete; it must not be interpreted as an exhaustive game dump.
- `feature_test_plans.py` derives candidate metrics from the current game's observable numeric/Boolean values. Name overlap is only a hypothesis, never proof of the intended game mechanic.
- `/featureplan <number>` gives user-approved, read-only feature-specific test guidance for the saved script.
- `dynamic_outcomes.py` preserves the latest ten version-, server-, and feature-bound OFF/ON comparisons. `/featuretrials <number>` displays the repeated rate differences; it does not claim causality or gameplay correctness.
- The existing Fix path now explicitly instructs Qwen to repair the smallest defective feature and preserve valid callbacks, remotes, and UI. It still returns a full file to satisfy the existing delivery contract; module hot-swapping is NOT implemented.

## Unchanged behavior

The game-switching APK/companion, Discord Generate/Stop, OpenRouter provider, Snowy startup gate, delivery pipeline, and old before/after commands are not replaced. No gameplay actions are automatically fired and no purchase, sell, trade, or other irreversible action is auto-tested. Only use authorized test sessions and respect Roblox/game rules.

## How to test

1. Stage this release without overwriting your `.env`, `.venv`, or `data/`.
2. Run `python -m pytest -q test_autonomous_verification.py test_dynamic_outcomes.py test_feature_outcomes.py tests/test_prompts.py tests/test_game_intelligence.py tests/test_helper_remote_contract.py tests/test_evidence_coverage.py tests/test_game_switch.py tests/test_feature_audit.py`.
3. Run `python -m compileall -q .`.
4. Only while no generation is running, deploy using your existing staged deployment and rollback process. Do not replace the working Android app or bridge.
5. In a supported game channel with a saved script, use `/featureplan 1`. If appropriate and safe, take several OFF/ON comparisons using the existing `/featureoffstart`, `/featureoffend`, `/featureonstart`, `/featureonend` commands, then run `/featuretrials 1`.
6. Observe the targeted scan stage during a small generation/revision and compare its object evidence against the general inventory. No evidence or verification claim should be made for unobserved server behavior.

## Limits and follow-up

These tests establish reliable *observations*, not universal working scripts. Names can be misleading; background gameplay trends can confound rate comparisons; unknown game effects need more sensors, user-approved expected-outcome conditions, and eventually controlled live device testing. Scanning and runtime behavior have not been tested on the live Oracle VPS/UGPhone. Preserve the prior ZIP for rollback.
