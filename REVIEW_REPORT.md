# ScriptBot independent hardening review — 2026-11-09

**Verdict: improved offline-tested release candidate, not a production certification.**

This review uses the attached `scriptbot_evidence_reliability_20261109(1).zip` as its baseline. The attached engineering brief was followed without contacting Discord, spending model credits, connecting to a live MCP executor, changing the VPS, or rebuilding Android.

| Evidence category | Result |
|---|---|
| Original Python baseline | 193 passed, 2 skipped; all 319 Python files compiled |
| Patched Python suite | **245 passed, 2 skipped, 0 failures/errors**, 32.23 seconds; all **323 Python files compiled**. Exact logs are in `review_results/` |
| New regressions | Scan transport/completeness, Lua hierarchy simulations, contracts, cancellation, switching, metering, continuation, provenance, control discovery and staged rollback |
| Bridge panel | TypeScript snippet transpiled and its local route simulations passed; full bridge build unavailable |
| Live deployment | **Not performed** |
| UGPhone functional verification | **Not performed** |
| End-to-end gameplay behavior | **Not established** |

## Components actually supplied

The original package contains 19 top-level Python modules, 27 Python test files, 273 historical Python deployment/probe scripts, two TypeScript bridge route snippets, shell/systemd/PowerShell helpers, and three historical Lua examples. The patch adds three top-level Python modules and one regression-test file. `review_results/component_inventory.json` inventories every packaged component.

- **Python runtime:** `bot.py`, `discord_app.py`, `pipeline.py`, `llm.py`, `llm_cli.py`, `mcp_client.py`, `roblox.py`, `config.py`, `store.py`, the switch/status/ADB helpers, metering, feature audit/receipts, intelligence, and generation/evidence guards.
- **Bridge:** only route snippets and installation/probe helpers are included. The complete Node bridge, connector implementation, dependency lock and current server routing configuration are absent.
- **Android:** a PowerShell build recipe referencing a different machine's source directory is present. **No Android project, Java/Kotlin sources, Gradle project, or APK is supplied.** Accessibility, deep links, background restrictions and reconnect behavior require the existing UGPhone installation.
- **Snowy:** scripts fetch a mutable remote library URL. The library source is not vendored or hash-pinned here. Its current live API was not tested.
- **Historical material:** `deploy/probe_*`, `deploy/patch_*`, `discord_app.py.pre1143sync`, and old release notes are retained for traceability. They were not executed as deployment instructions. Some probes perform gameplay actions; do not run them indiscriminately.

## Concrete defects fixed

### Inventory and evidence

1. **False completeness at the depth limit.** The original scanner stopped descending at depth seven without marking unvisited children incomplete. The revised Lua explicitly records depth, time, queue, record, encoding and access limits.
2. **Missing roots after a nil entry.** An optional missing PlayerGui could terminate `ipairs(roots)` before Backpack/leaderstats. Roots are now appended individually.
3. **Mixed pagination snapshots.** Every old page independently rescanned a changing hierarchy. Pages now use one nonce-bound frozen metadata cache, checked against place, job, total and visited counts, with a 45-second cache TTL and 30-second Python scan deadline.
4. **Connector truncation.** Four records embedded in one returned string could exceed the connector's documented 500-character per-value ceiling. The scanner now returns one metadata value plus separately encoded records, each below that ceiling. Actual Lua simulator tests assert the byte bounds.
5. **Misleading shortened paths.** Overlong, ambiguous dotted-name and duplicate full paths are omitted and mark the scan incomplete. Paths are never shortened and subsequently treated as exact identities. A single `GetChildren()` allocation remains outside an enforceable memory/time bound.
6. **Broken escaping and malformed cache handling.** Complete JSON-quoted transport values are decoded properly; malformed/truncated pages, inconsistent counts, duplicate records, wrong nonce/place/job and invalid signed snapshot shapes are rejected. Future timestamps and non-finite timestamps fail closed. Snapshot writes use unique temporary files, fsync and atomic replacement.
7. **Stale cache promoted to current evidence.** Failed scans no longer silently substitute a previous job's snapshot. Current evidence belongs to the operation, separate from historical on-disk reports. Old schema-1 snapshots are not accepted by the new loader; a fresh scan is needed.
8. **Name-only class rejection.** A Tool called `Bid` in Workspace no longer proves that a distinct `ReplicatedStorage.Bid` cannot be a remote. Class contradictions require an exact statically resolved path. Positive exact-path evidence can be used even in a partial scan; absence cannot.
9. **Wrapped controls missed by audit.** `add(section, "Toggle", {...})` controls in the supplied Lua examples were invisible to the audit. They now receive feature entries and the existing callback checks. Dynamic factories remain a documented coverage limit.

### Feature contracts and remote calls

`feature_contracts.py` supplies typed object evidence, observed argument schemas and per-control contracts. Each recognized feature has observed paths/classes, schemas when available, expected-effect status, a conservative manual test plan, explicit evidence level, structural status and an untested behavior label.

**Expected gameplay effects remain unknown unless separately established.** A title such as “Sell” does not establish semantics. No behavior is promoted to verified by these changes.

Passive observations now record exact path, class, place/job and argument **types**, rather than serializing player values. Typed observations are passed separately from prompt text: an object name containing a fake Markdown evidence section cannot mint a contract. The passive observer is cleaned up on failed/canceled context gathering.

New Generate/Fix/Update candidates are rejected when an attempted remote action lacks matching current object evidence and an observed argument-type contract. Dynamic dispatch, unresolved helpers and argument expressions are conservatively rejected. **This intentionally reduces what the model can generate when evidence is missing.** Existing saved Lua and the Android binary are preserved.

This is a conservative static resolver, not a full Luau type system, security boundary or semantic proof. Matching argument types does not prove that a value is appropriate, safe, or accepted by the server. The default whole-file generation path still needs controlled live review, especially for startup side effects and dynamically constructed code.

### Lifecycle, selection, providers and artifacts

- Recheck selection after every awaited switch callback. Stale selections cannot succeed merely because an older poll returned the requested place.
- Apply the switch deadline to executor polls, progress callbacks and Android recovery. Cancellation propagates.
- Serialize pipeline runs because the bridge's active-client routing is shared across games. Check the bound selection before paid calls, before executing a candidate, at operation completion and at the file-delivery boundary.
- Stop waits a bounded interval for cleanup and retains ownership while cleanup is pending. The button acknowledges Discord promptly and no longer force-removes pipeline locks. Cancellation during startup attempts a bounded, place-checked unload before closing MCP.
- Dashboard data refuses a mismatched active place; optional teleport confirmation uses exact parsed place IDs instead of substring matching.
- Every tracked operation has a configurable `MAX_RUN_SECONDS` deadline (default 1800 seconds), in addition to request and attempt ceilings. Bounded cleanup may extend cancellation by a few seconds.
- API cancellations, transport failures and rejected/uncertain provider responses produce unknown-cost entries. Unknown does not mean free. Existing local monthly accounting remains a **soft** ceiling; enforce monetary limits at the provider too.
- Continuation stays with the original endpoint/model even when that `LLMClient` has an internal fallback. A continuation failure cannot silently splice in another model.
- MCP tool/argument resolution no longer selects arbitrary substring matches or unrelated required parameters. Response IDs must match. An expired-session tool invocation is not automatically replayed after losing the selected-client context.
- Saved versions include SHA-256, provider/model and explicit startup-only verification metadata. Reads reject modified saved Lua. Export filenames include place ID and a content-hash suffix, preventing same-name/version collisions.
- Result evidence includes run/model/call/cost provenance. Delivery rejects a mismatched Lua/evidence hash and a superseded selection. Failed candidates have separate hash-bound rejected provenance and bounded retention.

## Deterministic Snowy shell: implemented, opt-in

`snowy_shell.py` assembles a fixed shell around up to five small modules. It owns the UI, callbacks, unload hook, connection tracking and periodic scheduling. Controls are labeled untested. Repeated work uses bounded intervals and shell-owned cancellation; partial initialization cleans up. Simulated tests exercise startup, callbacks, repeating work, unload idempotency and initialization failure. Assembled sample output also passes the existing static gates.

**It is not wired in as the default model-output format.** Switching the current working generation path to a new module protocol without live Snowy/UGPhone acceptance would introduce a separate compatibility risk. `MODULE_SHELL.md` documents the callable interface. Modules remain trusted/reviewed Lua, not sandboxed code; every intended effect still requires evidence and testing.

## Validation and failure inventory

The original suite ran in an isolated Python environment. It had no failures, but missed the subsequently reproduced switch race, malformed-snapshot crash, fuzzy tool mismatch, scan defects and wrapped-control omission. Representative original failures are reproduced in `baseline_reproductions.log`.

Two tests remain skipped because `/mnt/data/place-85834455114754_v9.lua` was not supplied:

- `test_feature_audit.py::FeatureAuditTests::test_actual_v9_known_issues`
- `test_stronger_features.py::MoreFeatureTests::test_v9_additional_dead_settings`

No replacement fixture was invented. The original three supplied Lua examples are different files. The patched audit finds 30, 30 and 32 recognized control tables in them, with two callback blockers each under the existing conservative Input rule. These flag-based inputs may depend on library behavior the static audit does not resolve. The files retain their historical names; **“verified” in a filename is not a new validation result.** They are not silently used to bypass failed generation.

One dependency warning concerns `audioop` deprecation in discord.py. It is recorded rather than suppressed. The exact tested environment is Python 3.12.14, discord.py 2.7.1, aiohttp 3.14.4, pytest 9.2.0, pytest-timeout 2.4.0, Lupa 2.8 and TypeScript 5.9.3. `requirements-tested.txt` records the Python dependency versions. Runtime dependencies were not changed on a live system.

| Failure category | Offline coverage and limit |
|---|---|
| Network timeout / provider 429 | Existing simulated HTTP/provider tests plus cancellation accounting; no real provider outage exercised |
| Missing/wrong MCP tool | Existing preflight tests plus exact-name, argument and response-ID regressions |
| MCP session expiration | Tool invocation is not replayed; full server restart needs live testing |
| Unresponsive Android/poll/stage | Bounded callback simulations; no physical/cloud Android process exercised |
| Stale panel / A→B selection | Local TypeScript route simulation and Python selection races |
| Canceled task | Selection-bound work, pending Stop ownership, startup unload and deadline/lock release |
| Truncated/malformed model output | Existing continuation, streaming, contract recovery and static preflight tests; no comprehensive native Luau compiler run |
| Partial game scan | Actual scanner Lua executed against simulated roots, deep/wide trees, caps, duplicates and changing pages |
| Evidence corruption/injection | Typed/schema/checksum validation and prompt/evidence separation; SHA-256 is integrity checking, not adversarial authentication |
| Source deployment / rollback | Temporary-tree apply/rollback, protected paths, conflicts and full-release rehearsal; no service restarted |

## Outstanding release blockers and acceptance metrics

1. **Live switching:** at least 20 A→B→A cycles, including same-place retry, process restart, bridge reconnect, stale panel, phone offline and rapid reselection. Require zero wrong-place executions or false confirmations; record median/p95 join time within the configured deadline.
2. **Delivery integrity:** every newly delivered file matches its evidence SHA, passes all available static gates and is labeled startup-only or untested accurately. Zero known static blockers accepted as a new successful candidate. Historic sample warnings are not production passes.
3. **Gameplay:** exercise each enabled feature in controlled conditions with before/after evidence, repeat after unload/rejoin, and bind receipts to the exact file hash. No automatic purchase/sale/trade tests. Use explicit consent for irreversible actions.
4. **Spend:** observe request count and cancellation accounting in the actual provider. Verify a provider-enforced cap. Unknown-priced calls must remain visible; local accounting cannot guarantee a hard dollar limit.
5. **Stop and restart:** verify that canceled work cannot execute/deliver later, and no stale hooks, worker process or repeating feature survives cleanup. Current tests simulate these conditions; the phone/executor can still fail to cooperate.
6. **Rollback:** rehearse the source rollback on an idle VPS and verify original hashes, unchanged configuration/data and resumed startup. The included systemd examples assume `/home/ubuntu`; adapt to the actual Oracle Linux service account/path.
7. **Uptime:** complete a 24-hour supervised soak, then a seven-day pilot, with no unbounded retries, orphan work, wrong-game execution or misleading feature claims. Record failures rather than estimating a “production-ready percentage.”

The full bridge, Android source/binary and live account access are needed to close the remaining environment-specific gaps. This patch does not guarantee arbitrary third-party game mechanics, complete game extraction, server-only source access, or universal script correctness.
