# ScriptBot evidence-guided repair patch — 2026-11-11

Base: scriptbot_fulfillment_failure_clarity_20261111.zip. The patch ONLY updates the Python generation/repair prompt; it does not change Android, bridge, queue or any runtime game action.

Changes:
- When a generated script invents unobserved object names, the repair prompt receives up to 12 exact object paths/classes seen in the current-session inventory.
- The prompt explicitly distinguishes object existence from an authorized, observed gameplay contract.
- Static and live verification gates are not relaxed. Missing action evidence is still an unsatisfied request.

Install on Oracle Linux:
1. Back up the complete current project, including its data directory, and stop the bot.
2. Extract this patch outside the project directory.
3. Run `.venv/bin/python /path/to/extracted/apply_patch.py --target /path/to/ScriptBot` (dry-run checks hashes).
4. If the dry run passes, rerun with `--apply`.
5. Run `.venv/bin/python bot.py --check` from the project and restart the bot.

Never overwrite `.env`, `.venv` or `data/`. If baseline hashes disagree, stop; merge your newer edits manually. Replacing the full source package is NOT recommended for a customized VPS installation. Tested offline only.
