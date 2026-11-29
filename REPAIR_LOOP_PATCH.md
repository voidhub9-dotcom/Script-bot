# ScriptBot — bounded repair loop patch (2026-11-08)

## Summary

This patch targets repeated large, speculative Luau output and costly repair loops. It does **not** change the game switching, Android companion, MCP bridge, Discord delivery, OpenRouter key settings, or live verification contract.

Changes:
1. A compact, known-structure Snowy UI reference is supplied in the game-specific generation prompt. The output is **not** blindly spliced with that reference. The verifier remains the authority.
2. Unspecified broad requests now prioritize at most five evidence-backed features rather than dozens of invented remote actions. Explicitly requested features remain in the user request; unsupported ones must be disclosed instead of stubbed.
3. Existing source is retained (bounded to 44,000 characters) in static-issue repair prompts, so the next answer can correct the previous implementation instead of starting without its code. Broken candidates are still never delivered.
4. Repeated static contract failures are fingerprinted without unstable line numbers. Generation stops if there is no reduction in blocking errors after a small number of attempts.
5. At most two output continuation rounds per attempt, instead of ten; incomplete Lua still fails the gate.
6. The prompt explicitly separates observed RemoteEvents/RemoteFunctions from folders, tools and GUI objects.

## Deployment

1. Save a backup of the running VPS release and compare changes against it. This ZIP is derived from `scriptbot_provider_contract_recovery_20261108.zip`; do not blindly overwrite newer VPS-only changes.
2. Install only the new/changed Python files `pipeline.py`, `llm.py`, and `generation_guard.py` after checking current running jobs are idle. No `.env` or `data/` replacement is required.
3. With the existing virtual environment, run `python -m compileall -q pipeline.py llm.py generation_guard.py` and `python -m unittest discover -s tests -p 'test_generation_guard.py' -q`.
4. Restart `scriptbot.service` only when no generation is active. Verify logs, `/phone`, and a short small-feature test.
5. Roll back by restoring the backed-up source and restarting only when idle.

## Known limitations

- Output contract validation remains a conservative static check; it is not proof that arbitrary gameplay actions succeed.
- A model may still fail when supplied with insufficient game observations. The correct behavior is to report the absent evidence, not fabricate mechanics.
- No VPS, Discord, or live UGPhone validation was performed in the build environment.
- The patch does not implement multi-module synthesis or an automated behavioral test harness.
