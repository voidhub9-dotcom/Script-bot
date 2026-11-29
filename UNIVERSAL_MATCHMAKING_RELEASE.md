# Universal matchmaking interaction flow (2026-11-10)

## Summary
The lobby queue runner now classifies observed visible menu controls into party size, new/empty save slot, difficulty, map and confirmation actions. It revisits the menu after each action, choosing safe defaults (solo, normal, fresh first slot, unique confirmation) or requesting Qwen's index choice for multiple candidates. Exact GUI references are retained in memory; Qwen receives bounded labels and paths and cannot supply executable Lua. A successful click is never treated as a successful teleport.

## Safeguards and limits
- Only operates when visible on-screen text indicates a public matchmaking UI.
- Rejects paid/private/VIP/store, deletion, overwrite, reset and other high-impact labels.
- An existing save slot is **not** assumed safe; a slot is considered only when marked new/empty/unused or when the Moon dialog explicitly says no saved moon exists.
- At most seven menu interactions per queue attempt, with repeated-click cooldown and a bounded overall queue timeout.
- When multiple equally safe controls remain, waits for Qwen's bounded index. Without a suitable control, does not fabricate one.
- Does not invoke server remotes or set arbitrary gameplay destination IDs.
- Requires same-universe verified destination PlaceId to continue gameplay analysis.
- Real Roblox/UGPhone GUI action success has NOT been verified. Executor input APIs, camera overlays and unexpected custom menus may still block automation.

## Changes
- `auto_queue.py`: generic menu state machine, nested visible button label inspection, staged selection and source-aligned Qwen option labels.
- `tests/test_universal_matchmaking.py`: new static compatibility and safety regression tests.
- `tests/test_moon_queue_ui.py`: updated legacy tests for generalized menu behavior.

## Deployment
1. Back up the current `/home/ubuntu/scriptbot` directory or at least the existing `auto_queue.py` and configuration.
2. Extract this ZIP in a staging folder; compare `auto_queue.py` against your running version and preserve `.env`, systemd units, and MCP bridge installation.
3. Run `python -m unittest discover -s tests -p 'test_*queue*.py' -q` and `python -m unittest discover -s tests -p 'test_universal_matchmaking.py' -q` with the bot's Python environment.
4. Restart the bot only when it has no active generation. Try a non-purchase, empty-save solo game first and inspect queue diagnostics.
5. If the menu is unrecognized or automation fails, restore the backed-up `auto_queue.py` and restart the bot.

## Verification
Queue regressions (58 tests) and universal tests (5 tests) passed in the build environment. Complete suite attempted 285 tests, with three missing dependency import errors (`discord.py` and `lupa`). The ZIP is checked for integrity. Real end-to-end play was not available here.
