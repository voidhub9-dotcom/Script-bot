# ScriptBot reliability release — 2026-11-07

## Included

This source release builds on `scriptbot_generation_fix.zip` and retains the existing Discord Components V2 UI, game resolution, Snowy script requirements, explicit panel selection, MCP wiring and per-game `.lua` delivery contract.

### Generation and resilience

- Correctly extracts Lua inside model code fences and FreeBuff's BEGIN/END transport markers; rejects terminal chrome and random prose.
- Detects incomplete model output, requests bounded continuation, and deduplicates overlapping lines.
- Retry errors from configured LLM providers; rotate/fall through to the next provider when outputs are structurally invalid.
- Keep diagnostics visible per attempt; preserve the original game request and a bounded candidate script during repairs rather than appending unbounded model chatter.
- Up to **5 generation attempts** by default; up to **3 revision attempts** by default; safe configurable maximums 8 and 6. Continuation remains limited to 10 chunks per attempt, with a 200 KB output bound.
- Reject missing Snowy UI load, window, UI Settings tab, unload registration, TODOs, and empty callback stubs before a live run.

### Live smoke-test confidence

- Prevent duplicate per-game runs, even if a generation takes longer than the previous 15-minute TTL.
- Clear a prior unload hook and verify that the new run registered a callable one.
- Gather a clean GUI/console baseline, check requested place before and after, reject new console errors, wait through startup and soak periods, and require a newly observed ScreenGui. A generic `loaded` marker alone never qualifies.
- Fail closed on unavailable console and bridge readiness inspections.
- **This remains a startup smoke test, not a functional test of all toggles or remote game mechanics.** Live UGPhone/executor testing is still needed.

### Operations and data

- Cancellation now signals the FreeBuff CLI worker and kills its tmux session instead of merely cancelling the outer asyncio task.
- Atomically write session JSON, selected game state and versioned Lua scripts to reduce partial files after interruption.
- Capped unattended first-join retries: immediate, then after 15 minutes, then after 60 minutes; after three failures, manual Generate is required.
- Do not package live tokens, `.env`, user session data, or cached output.

## Run local tests

```bash
cd /home/ubuntu/scriptbot
. .venv/bin/activate
bash deploy/selftest.sh
```

This uses a **mock** MCP bridge and synthetic model answers; it does not prove the real executor, Roblox, Snowy CDN, tunnel or Discord services work. The Discord UI tests run only when `discord.py` is installed.

## Safe update process on the existing VPS

1. Do **not** interrupt an active FreeBuff generation. From SSH, check `ps -eo pid,etimes,cmd | grep '[f]reebuff'` and the Discord channel's progress. Use the **Stop** button if you need to cancel, then check it has stopped.
2. Back up `/home/ubuntu/scriptbot` first, especially `.env` and `data/`. Keep the backup private because it contains credentials and session data.
3. Upload this ZIP to the VPS; unpack into a temporary directory, then copy the updated source files into `/home/ubuntu/scriptbot/`. Preserve the original `.env`, `.venv`, `data/`, and any local changes to the bridge.
4. Activate `.venv`, ensure dependencies are installed, run `bash deploy/selftest.sh`, then run `python bot.py --check`.
5. Only after a passing smoke test and no active generation, restart the bot using `sudo systemctl restart scriptbot.service` (systemd service name from handoff). Confirm using `sudo systemctl status scriptbot.service` and `sudo journalctl -u scriptbot.service -n 100 --no-pager`.
6. Test via `/menu` with one game. Confirm that the connected executor is in the selected place, that the Snowy UI appears, that the console remains clean, and that Discord receives exactly one versioned `.lua` attachment after the verification gate passes. Test a deliberate empty-response simulation in staging if possible.
7. Rollback: stop the service when idle, restore the backed-up source files **without** rolling back newer `data/` session state, re-run checks, then restart.

**Separate components not updated by this archive:** JoinKeeper APK, MCP bridge Node/TypeScript runtime, Cloudflare tunnel, FreeBuff installation, Roblox/Delta app state, and the live VPS. The deployed bridge needs to support the existing `get-data-by-code`, `get-console-output` and execute tools for strict verification. The bridge panel route remains supplied in `deploy/bridge-panel-route.ts` but is not automatically installed on the VPS by extracting the bot source.

## Limits and responsible operation

Never treat an accepted smoke check as a guarantee of working game mechanics. Avoid submitting scripts you cannot inspect on a game/account you do not control. Auto-generated Roblox/client scripts and executor behavior may violate a game's rules or Roblox's terms; this release adds reliability diagnostics rather than bypassing game protections.
