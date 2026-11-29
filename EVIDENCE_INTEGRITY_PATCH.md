# ScriptBot evidence-integrity patch — 2026-11-09

## Problem
The model sometimes explicitly admits in its response that it guessed game-specific remote names, inserted placeholder remote calls, or invented mechanics. Startup verification and the existing static audit can still pass because a missing remote wrapped in `pcall` does not necessarily produce a console error.

## Changes
- New `evidence_gate.py` checks explicit admissions in model commentary (outside extracted Lua code).
- Both Generate and Fix reject these candidates *before* live execution or delivery.
- Rejected Lua is preserved for diagnostics; existing repair logic receives a directive to **remove** unsupported controls rather than silently swallowing errors.
- The existing stall detector stops repeated unsupported-mechanic admissions.

## Scope and limitations
This is an evidence-integrity filter, not a proof of functionality. It does not infer the validity of all remote paths, detect fabricated code when the model fails to admit it, or automatically verify what a gameplay action actually accomplishes. The correct follow-up is read-only game inspection, evidence-aware feature planning, and safe behavior verification.

## Deployment
Compare with running VPS source before applying. Back up production files and do not restart during generation. Keep `.env`, `.venv`, `data/`, MCP bridge, and the Android app unchanged. Replace/add Python source only; re-run the test suite and a live end-to-end test before promoting to production. No secrets are included in this archive.

## Local checks
`python -m pytest -q tests/test_evidence_gate.py tests/test_feature_audit.py tests/test_generation_guard.py tests/test_signature.py tests/test_llm.py tests/test_openrouter.py tests/test_hardening.py tests/test_game_switch.py tests/test_snowy_callback_contract.py tests/test_verify.py`
