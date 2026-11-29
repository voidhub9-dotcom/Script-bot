# Game Intelligence — Read-only scan integration

## What it does

When ScriptBot gathers context after joining a requested game, it uses the existing MCP `get-data-by-code` tool to collect **client-visible object metadata only** from ReplicatedStorage, Workspace, LocalPlayer.PlayerGui, Backpack and leaderstats. It never sends remote calls, never extracts script source/bytecode, and never reads server-only services. It does not collect value contents, player identifiers or chat messages.

Per-page results are intentionally small to tolerate the bridge's single-return-value truncation. Up to twelve pages of two objects are collected; if more objects exist, the registry is marked **incomplete**. Thus this is an inventory sample, not a full game dump. An empty or truncated inventory is **not** evidence that a remote is absent. Future optimization should add specialized remote-only scans and cursor support inside the bridge.

Each scan saves `data/intelligence/<placeId>.json` atomically. It contains object path, class, name, capture time, completeness, and an explicit `behavior: unverified` marker. Only the relevant excerpt is included in the LLM context. The model is instructed to use exact observed paths, not names inferred from user requests.

When a **complete** snapshot identifies a remote key as only a non-remote class, the output is rejected before runtime. Incomplete snapshots provide context but cannot be used for hard absence claims.

## Deploy

Before deployment, compare against your live `/home/ubuntu/scriptbot` source. Back it up; preserve `.env`, `.venv`, `data/`, bridge, JoinKeeper and phone companion. Don't restart while a generation is active.

Changed files:
- `pipeline.py` integrates read-only inventory, stores/loads snapshots, and checks source/registry contradictions.
- `game_intelligence.py` new standalone scanner, strict parser and atomic registry storage.
- `deploy/game_intel_report.py` read-only snapshot viewer.
- `tests/test_game_intelligence.py` focused offline tests.

From the installed Python source folder:

```bash
python -m unittest discover -s tests -p 'test_game_intelligence.py' -v
python -m compileall -q game_intelligence.py pipeline.py
python deploy/game_intel_report.py 85834455114754
```

The report command works after at least one **connected generation/context gathering** run created the snapshot. It uses no API credits and makes no Roblox calls. For machine-readable output, add `--json`.

## Limits and acceptance

- An inventory **does not establish** remote argument signatures, event meanings, or server-side effects.
- The scan does not expose game source code, and cannot inspect server-only logic.
- Check your live connector's `get-data-by-code` serialized output. If its 500-character per-value truncation still affects two-record pages, reduce `PAGE_SIZE` and matching `local limit` to 1.
- Live acceptance: check the generated JSON uses the intended place ID, shows valid object paths/classes, never includes scripts' Source or values, and ScriptBot still reaches OpenRouter and delivery.
- Live UGPhone and Discord integration has **not** been performed in this build environment.
