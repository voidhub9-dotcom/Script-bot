# Changelog

## 2026-11-29 — Bug-fix and hardening round

All changes are offline-verified: 712 tests pass, 0 failures
(704 pre-existing + 8 new regression tests).

### Fixed

- **pipeline.py — session supervisor blocked every retry after a measured failure.**
  When a generated script failed live verification with an observed failure
  (console errors, missing ScreenGui, unload hook not callable, wrong place),
  the supervisor operation was left dangling and closed as `interrupted`,
  quarantining the session. Every later attempt — including with a corrected
  script — was rejected with "session quarantined, interrupted or recovering"
  until a manual `/sessionreset`. Measured failures now close the operation as
  `startup_failed` (retryable `degraded` state); uncertain outcomes (transport
  loss, cancellation) still interrupt and require operator review.
- **discord_app.py — `/featureplan` NameError.** The command's `except`
  clause referenced `MCPError` without importing it (sibling commands each
  import it locally). Any error inside that try-block raised `NameError`
  instead of showing the operator the "Plan unavailable" message.
- **tests/test_mcp.py, tests/test_verify.py — stale mock bridges.** The
  pipeline's live-identity probes were upgraded
  (`SB_LIVE_PLACE:`, `SB_SESSION_ID:`, `SB_SNOWY_STATE:`, and the
  `tostring(game.PlaceId)..","..tostring(game.GameId)` probe) but the mock
  bridges still answered with unrecognized values, so client adoption and
  place confirmation could never succeed and both integration tests failed.
  The mocks now speak the current protocol. `test_mcp.py`'s "different game"
  reference also used the same universe id as the live client, which the
  pipeline legitimately adopts as a same-universe sibling place; it now uses
  a distinct universe.
- **tests/test_verify.py — stale expectation.** `scenario_always_broken`
  predates the universal-toolkit fallback (which delivers the toolkit
  instead of raising; see `UNIVERSAL_TOOLKIT_RELEASE.md`). The scenario now
  pins `universal_toolkit=False` to keep exercising the documented
  raise-as-before path.
- **probe_gather.py — import crash.** It opened the deleted
  `/home/ubuntu/scriptbot/.env` at import time (raw `FileNotFoundError` on
  every machine, including the VPS since the old tree was removed). It now
  uses the shared `config.load_env()` helper.
- **23 deploy/ops files — dead VPS path.** `deploy/scriptbot.service`,
  all `set_*_env.py` switchers, `install_services.sh`, `deploy_release.sh`,
  the `extract_*.py` path injectors, pane/panel probes, universe backfill
  helpers and `bridge-panel-route.ts` all pointed at `/home/ubuntu/scriptbot`,
  which was deleted on 2026-11-26 (live tree: `/home/ubuntu/scriptbot2`).
  All repointed; `SCRIPTBOT_HOME` override preserved in `deploy_release.sh`.

### Added

- **tests/test_regression_fixes.py** — 8 new regression tests: measured
  startup failure allows retry / uncertain outcome still blocks retry;
  malformed env values produce a clear `ConfigError`; valid env values still
  clamp to their documented bounds; the `/featureplan` error-handler imports
  are verified structurally.
- **config.py — clear env validation.** Numeric environment variables now
  fail fast with a `ConfigError` naming the variable and its allowed range
  (`REQUEST_TIMEOUT must be an integer between 45 and 900, got 'abc'`)
  instead of a bare `ValueError` traceback. Empty values fall back to the
  documented default; clamping behaviour is unchanged.
- **.env.example — documented 18 newer runtime toggles**
  (`UNIVERSAL_TOOLKIT`, `GAME_PROFILE`, `PROFILE_ACTIVE_PROBE`,
  `PROFILE_OBSERVE_SECONDS`, `PROFILE_READ_SCRIPTS`, `AUTO_LEARN`,
  `GAME_MONITOR`, `AUTO_REQUEUE`, `SESSION_SUPERVISOR_ENABLED`,
  `SESSION_RECOVERY_*`, `GENERATE_ATTEMPTS`, `REVISE_ATTEMPTS`, `DATA_DIR`)
  with their defaults, so operators can discover them.
- **CHANGELOG.md** — this file.
- **.gitignore** — local tool caches (`.pytest_cache/`, `.mypy_cache/`,
  `.ruff_cache/`).

### Improved

- **deploy/selftest.sh** — prefers the project `.venv` python (the documented
  way to run tests; system python often lacks pytest) and degrades gracefully
  when the optional `pytest-timeout` plugin is absent instead of aborting.
- **Archive hygiene** — test/linter residue (`data/`, caches, `__pycache__`)
  is no longer shipped.

### Verification

- Full suite: 712 passed, 0 failed (Python 3.12.14)
- Same result under alternate config matrices: `UNIVERSAL_TOOLKIT=0`,
  `GAME_PROFILE=0`, `SESSION_SUPERVISOR_ENABLED=0`, `DETERMINISTIC_SNOWY_SHELL=1`,
  `QUALITY_ROUTER_ENABLED=0`, `OPENROUTER_STREAM=0`, `PASSIVE_OBSERVATION_SECONDS=30`,
  `AUTO_LEARN=0`
- All embedded Lua probe/navigation templates compile
- All shell scripts pass `bash -n`
- `bot.py --check`, `deploy/production_check.py` behave as designed
- Static analysis: pyflakes clean (no undefined names), ruff bugbear/async
  rules reviewed, mypy flagged items all confirmed guarded

### Live testing (sandbox, 2026-11-29)

- **deploy/live_smoke.py** — new end-to-end live smoke harness (loopback only,
  no external services): a real MCP HTTP/JSON-RPC bridge server on 127.0.0.1,
  then the production `production_readiness.probe_bridge` health check and a
  full `pipeline.generate()` cycle with a stub LLM — broken candidate →
  measured console failure → retry with fixed candidate → live startup
  verification (console/soak/probe/hook/UI) → session supervisor ends
  `healthy` → run recorded in the usage ledger. Result in sandbox: PASS.
- **Live Discord API check** — the real discord.py login path reached
  discord.com from the sandbox and failed auth exactly as expected
  (`LoginFailure: Improper token has been passed`), confirming the client
  wiring and network path.
- **Live Roblox API check** — `roblox.resolve()` against the real public API:
  name search ("brookhaven" → Brookhaven RP, place 4924922222, universe
  314654282) and place-ID resolution (114326934417838 → Break and Steal an
  Egg, universe 10765288803) both work live.
- **.github/workflows/ci.yml** — CI runs the full offline suite plus the
  live loopback smoke on every push and PR (Python 3.12).
