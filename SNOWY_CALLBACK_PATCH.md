# Snowy callback repair — 2026-11-08

This patch follows the bounded-repair release. It addresses callback false positives and more explicit generation instructions. It does **not** disable the structural or live checks.

Changes:
- `feature_audit.py`: accept a named callback only when a local function definition occurs earlier in the file. `Callback = unload` is not automatically a missing callback; `Callback = nonexistent` still fails.
- `generation_guard.py`: uses an inline explicit callback in the Snowy skeleton's Unload button, reducing model confusion and preserving the existing cleanup behavior.
- `pipeline.py`: empty-callback detection ignores comments and string literals; prompt requires actual toggle/button callbacks and describes the correct subset of supported `:Set` methods.
- `tests/test_snowy_callback_contract.py`: targeted regression coverage.

Installation: compare to the current VPS before deploying. Preserve `.env`, `.venv`, `data`, bridge, and Android setup. Do not restart an in-flight run. Restart only once the candidate installation has passed its tests.

Local validation: `python -m unittest tests.test_feature_audit tests.test_generation_guard tests.test_snowy_callback_contract tests.test_contract_recovery_v2 -q` (31 passed).

Limitations: this does not repair arbitrary missing game-specific callbacks, invent remote signatures, or prove that the game performs a requested action. A genuinely missing bidding callback still fails. If the same errors persist, capture the rejected Lua file and inspect the failing lines rather than requesting unlimited regeneration.
