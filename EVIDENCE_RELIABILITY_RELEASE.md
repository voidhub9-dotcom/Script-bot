# ScriptBot Evidence Reliability Patch — 2026-11-09

## Scope
Built from `scriptbot_game_intelligence_20261109.zip` (not the live VPS checkout).

This patch hardens the *read-only* game-intelligence inventory. It does not alter Android, Discord commands, OpenRouter selection, MCP bridge services, game switching, or the Roblox verification gate.

### Changes
- Increased maximum collected registry records from 24 to 64, with four compact records per response and a 16-page limit. Pages retain the existing small connector response contract.
- Prioritizes observed RemoteEvents, RemoteFunctions, UnreliableRemoteEvents, interactive objects, UI elements, and lastly value objects. Prioritization improves the odds of getting useful evidence without claiming comprehensive discovery.
- Bounded client scan at 5,500 visited nodes and seven levels. An exhausted scan is marked incomplete rather than claiming unobserved objects are missing.
- The parser rejects overfull or malformed inventory pages.
- Saved snapshot SHA-256 is now checked at load time. This detects unintended file corruption. It is **not** a cryptographic authentication system against an attacker able to rewrite the file and its checksum.
- AI context quotes game object paths as JSON strings and explicitly treats object names as untrusted data, not instructions.
- Five additional regression cases cover tampering, missing checksums, injection-shaped names, bounded priority and malformed pages.

## Validation
Run in the staged source directory:

```
python -m compileall -q .
python -m pytest -q tests/test_game_intelligence.py tests/test_evidence_gate.py tests/test_generation_guard.py tests/test_snowy_callback_contract.py tests/test_contract_recovery_v2.py
python -m unittest discover -s tests -p 'test_core.py' -q
python -m unittest discover -s tests -p 'test_preflight.py' -q
python -m unittest discover -s tests -p 'test_feature_audit.py' -q
python -m unittest discover -s tests -p 'test_game_switch.py' -q
```

No live MCP or UGPhone connection was tested. Do not call this fully production-verified.

## Deployment and rollback
1. Check no active Discord generation or FreeBuff/OpenRouter task is running.
2. Back up your current `/home/ubuntu/scriptbot` and copy the new ZIP to a **separate** staging folder.
3. Compare the live files with the staged `game_intelligence.py`, `tests/test_game_intelligence.py`, and this release note. If the VPS has later changes, **merge those changes** instead of overwriting newer code.
4. Run the listed checks in staging with the existing virtual environment.
5. Deploy the reviewed code and restart `scriptbot.service` only while idle; do not touch the running Android game-switching setup or Node bridge.
6. Test scanning the current selected game, then inspect `data/intelligence/<placeId>.json`. It should report `complete` correctly and never claim behavioral functionality from object names alone.
7. If scanning regresses, restore the backed-up Python source and restart while idle.

## Still necessary before production
- Test scanner behavior, timeouts, and disconnects on UGPhone; a slow game hierarchy may exceed the bridge's per-page deadline.
- Benchmark 20+ runs on several games; record feature-level observed outcomes, not just successful Snowy startup.
- Restrict claims to `structurally-valid`, `started`, `object-seen`, `behavior-observed`, and `behavior-verified` with reproducible evidence.
- Apply rate and cost ceilings to all model calls and back off on provider 429 errors.
- Test replayable behavior probes only in controlled conditions; do not automatically spend game currency, sell inventory, or make irreversible gameplay changes.
- Test deployment rollback, phone restarts and Cloudflare disconnections before unattended operation.

**No software can guarantee 100% working scripts across arbitrary third-party Roblox games.** The goal is to avoid delivering or claiming functionality without credible evidence.
