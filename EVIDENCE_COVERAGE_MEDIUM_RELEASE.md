# GPT-6 Medium evidence-coverage update — 2026-11-09

Baseline: `scriptbot_review_hardened_20261109(1).zip` (Astra-reviewed).

## Changes
- Adds a hash-bound `evidence_coverage` section to every generated feature audit report: count of controls with observed call shapes, observed objects only, and controls without linked evidence.
- Each report explicitly states `gameplay_verified=false` and `behavior_verified_count=0`. Neither client metadata nor a startup check can certify game feature outcomes.
- Bundles the user-supplied v9 Lua in `tests/fixtures/`, making two previously skipped quality-audit tests portable.
- Adds a read-only inspection CLI: `python deploy/evidence_coverage_report.py path/to/script.lua --output coverage.json`; optionally pass `--inventory path/to/scan.json`. No gameplay actions are executed.

## Local validation
- 60 selected regression tests passed, including both former v9 fixture skips.
- Python compilation and ZIP integrity checked.
- The complete test suite could not run in this environment because `discord.py` and `lupa` are not installed. The source bundle contains `requirements-tested.txt` to reproduce Astra's environment.
- No VPS, phone, executor, bridge, Discord or OpenRouter connections were touched.

## Installation
This is a **candidate**, not a certified production release. Stage and diff source against the actual VPS before deployment, and use the baseline release's `release_ops.py` / `ROLLOUT_AND_ROLLBACK.md` as appropriate. The release manifest was updated with Astra-baseline before-hashes for the changed files and validated in a read-only dry run against the exact uploaded Astra ZIP. Run `python release_ops.py plan --target /actual/scriptbot/path` first; reject and investigate any conflict. The deploy script still requires an isolated test environment and idle-service confirmation. Preserve `.env`, `.venv`, `data/`, the bridge and Android app; install only while idle.

## Remaining requirement
A gameplay feature is verified only with explicit before/after behavioral evidence in a controlled test. The counts here represent *metadata and static code inspection*, not outcomes.
