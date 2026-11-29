# Qwen-assisted queue selection (2026-11-10)

This build includes automatic lobby queue retries, visible public/default selection UI handling, and Qwen's optional candidate selection.

## Operation
- Run the normal Discord blank Generate workflow while the bridge is attached in the lobby.
- ScriptBot obtains live client identity and verifies universe; checks bridge Lua read/write capability.
- A read-only Lua scan enumerates up to five nearby high-confidence public queue pads.
- When at least two candidates exist, configured Qwen is optionally asked to pick a single candidate index using bounded object metadata (path, proximity, score). Model response is strictly parsed as `{"pad_index":N}`; it never provides executable code or arbitrary coordinates.
- Valid candidate is placed first in the same sorted live inventory. Existing navigation walks to up to three eligible pads, observes visible queue UI, and can attempt one clear free/solo/default button using supported client input, then waits for actual same-universe place change.
- If Qwen times out, fails, has no budget, or returns bad output, deterministic local ordering remains the fallback.

## Constraints
- No source from Qwen is executed. No `FireServer`, `InvokeServer`, arbitrary `TeleportService` destinations, purchases, or client CFrame writes are used.
- A button-click attempt is **not** a confirmed queue join; only a valid same-universe PlaceId transition counts as success.
- Qwen reasoning only improves choosing from *observed* public pads; it cannot make undiscoverable UI actionable.
- Qwen planning may consume an additional OpenRouter call when two or more pads appear.
- The UX still depends on the MCP bridge retaining `getgenv` state and the Roblox executor reconnecting after teleport.

## Deploy and rollback
Back up the existing `/home/ubuntu/scriptbot` source folder and its service unit settings, extract to a staging folder, review the diff, preserve `.env`, then replace source and restart `scriptbot.service` outside active generations. Roll back by restoring the backup. The VPS and UGPhone were not modified by this build.

## Validation
Local compile checks and available unit tests only; no live queue attempt or UGPhone test. Full unittest discovery has three import failures because `discord.py` and `lupa` are not available in the test container.
