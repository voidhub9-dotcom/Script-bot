# ScriptBot — Unattended General Utility Fallback

## Scope

This update removes the forced human demonstration from default General Utility generation. The existing game switch, connector, evidence gathering, model generation, feature audits, and live startup verification stay in place.

- If a **current-session, exact-path, observed remote call contract** exists, the existing OpenRouter/Qwen generation and validation flow is used unchanged.
- If no such contract exists, ScriptBot **does not invent remote names or arguments** and does not hang waiting for someone to press buttons. It generates a deterministic **read-only hub** with four useful inspections: game/server info, player leaderstats, character status, and a bounded nearby ProximityPrompt scan.
- The read-only hub is **not a gameplay automation success**. Discord labels it `READ-ONLY FALLBACK — no gameplay automation`. The machine-readable audit includes `delivery_mode: read_only_fallback`, `gameplay_request_fulfilled: false`, and `gameplay_behavior_verified: false`.
- The read-only hub must still pass structural/preflight checks and, when the generate operation requires it, the existing live Snowy UI verifier. Failed verification blocks delivery.
- Building the fallback uses **zero model API calls**; normal Qwen calls remain metered.
- FreeBuff is disabled **even if old FreeBuff keys remain in the environment** unless `ALLOW_FREEBUFF_PROVIDER=1` is explicitly set. Leave this at 0.

## Config

```
FREEBUFF_CLI=0
ALLOW_FREEBUFF_PROVIDER=0
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_FALLBACK_MODELS=
OPENROUTER_REPAIR_MODEL=
AUTONOMOUS_GENERAL_FALLBACK=1
PASSIVE_OBSERVATION_SECONDS=0
```

Preserve the real `OPENROUTER_API_KEY`, Discord/MCP tokens, the current game-switch and Android installation. OpenRouter credits are billed independently of ChatGPT subscriptions. No provider is guaranteed available.

`AUTONOMOUS_GENERAL_FALLBACK=0` restores fail-closed behavior if no gameplay call contract is observed. With that flag set to 0, `PASSIVE_OBSERVATION_SECONDS=20` can enable the old manual demonstration window. When autonomous fallback is enabled, the manual observation wait is skipped regardless of an older `PASSIVE_OBSERVATION_SECONDS` value in `.env`.

## Important limits

This does **not** autonomously discover hidden server-only game logic, bypass the game's permission model, prove arbitrary remote semantics, or make every gameplay script work. It is unattended operation with a transparent read-only fallback where evidence is insufficient. A separate, consenting and instrumented test environment is required to establish behavior of gameplay-changing features.

## Deployment

Do NOT replace the live bot blindly. The VPS may contain newer changes than this archive.

1. Upload/unzip into a separate staging directory (not `/home/ubuntu/scriptbot`). Compare `config.py`, `pipeline.py`, `discord_app.py`, `tests/test_core.py`, and `tests/test_request_fulfillment.py` with the running version.
2. Back up `/home/ubuntu/scriptbot` source and its service unit. Never copy staged `.env` over production `.env`, or overwrite `data/` or `.venv/`.
3. Run `python -m compileall -q .` and `python -m pytest -q tests/test_request_fulfillment.py tests/test_core.py` in a suitable test environment.
4. When no run is active, install the reviewed source changes with your existing staged release process; restart `scriptbot.service` once.
5. Use General Utility in a game with no observed call contract. Confirm it sends a **read-only** `.lua` with four inspection controls and *does not* claim gameplay verification; repeat with an evidenced game and confirm the normal Qwen generation path. Stop/restart checks and the live game-switch acceptance test are still required.
6. Roll back the backed-up Python source if an existing integration fails. Never uninstall or replace the working UGPhone app for this server-only update.

## Tests performed in build environment

251 runnable Python/pytest tests passed before final added success integration check; targeted tests for the read-only success path passed as well. Three environment-specific test files (`test_ui.py`, `test_dashboard.py`, `test_review_regressions.py`) were excluded because `discord.py` and `lupa` are unavailable. No live VPS, OpenRouter, or UGPhone test was performed.
