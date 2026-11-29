# Qwen-assisted Lobby-to-Gameplay, revision 2026-11-10

## What this changes

- Qwen **advises on public queue pads that the current Roblox client actually observed**. It does not invent new PlaceIds, remote arguments, or arbitrary Lua.
- After choosing the pad, the queue runner can **locally reposition the character to that observed pad** using `HumanoidRootPart.CFrame`. This is capped at 100 studs, attempted only on the first selected pad, and followed by normal walking/navigation fallback. Local repositioning is NOT a Roblox place teleport, and the server may correct or ignore it.
- If entering the pad reveals multiple supported, visible public queue buttons, ScriptBot can show Qwen their labels and paths and let it select one index. The in-client runner performs one guarded UI activation. It never executes Qwen's response as Lua.
- The bot continues to wait for a **real PlaceId change** and checks the destination's **verified UniverseId** before scanning gameplay and presenting features. No confirmed change means no reported success.

## Limitations

- This does not guarantee that a Roblox game's server will accept a client-side CFrame change, permit joining, or allow its UI to be driven using VirtualInputManager. It may be corrected by server movement validation or blocked by the executor.
- Multiple queue stages (mode, team, player count, countdown), ProximityPrompts, and obfuscated UI are not universally supported. The bot can report a timeout or unsupported action.
- No live VPS, Discord or UGPhone run was performed here. The update is local-source tested only. The runtime-safety, remote-contract, and feature-verification gates remain enabled.
- Qwen can use up to two additional short OpenRouter prompts: one for pad selection and one for queue UI selection. Additional UI advisories can occur if different menu choices are presented; repeated identical menu fingerprints are not re-queried.

## Deployment

1. Back up the currently deployed ScriptBot tree and your `.env`.
2. Extract this ZIP into a staging directory and compare code changes, especially `auto_queue.py` and `pipeline.py`.
3. Keep the existing MCP bridge, Android JoinKeeper, OpenRouter credentials, and `.env` unchanged.
4. Restart only the bot service after copying approved source files and verify its status.
5. Run Generate from a lobby and observe the new warnings about Qwen pad/UI choices and real PlaceId transition. Ensure the connector reattaches in the destination.
6. Roll back `auto_queue.py` and `pipeline.py` if the connection or client movement regresses.

## Static validation performed

- Targeted queue tests: 34 passed.
- Entire locally runnable suite: 253 tests passed, three test modules failed to import due to missing `discord.py` or `lupa`.
- Python compilation and package integrity checks passed.
