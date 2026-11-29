# Queue Interaction Detail Survey — 2026-11-10

## Problem
The Survey reported four prompts and four world GUIs for Sweep The Moon, but the selected Pad had `CanTouch=False`. Those counts alone do not establish whether the prompt is near enough to activate, enabled, or linked to the pad, or whether a different touch-enabled part is the actual trigger.

## Change
The existing reached-pad read-only survey now includes a bounded inventory of up to eight `ProximityPrompt` descendants in the selected pad's nearby model hierarchy: enabled state, action text, object text, host part name and measured distance in studs from the player's HumanoidRootPart. It also reports count and bounded names/distances for touch-enabled nearby parts. The previous marker and parser format remain supported.

## Reading the result
`Pon:Join:Moon:Trigger:4` means an enabled ProximityPrompt with action `Join`, object `Moon`, on part `Trigger`, four studs from the character. `Poff` indicates disabled. `T:TouchZone:2` is a nearby CanTouch-enabled part named TouchZone two studs away. These are client-visible hints, **not proof of a working queue action or permission to call remotes**.

## Limits
The survey is read-only and deliberately doesn't invoke arbitrary prompts or remotes. It scans a capped parent hierarchy, and some UI/trigger parts may be outside that hierarchy; full Roblox gameplay activation and MCP reconnect still need live verification. If no actionable control appears, review the world-space menu or actual Play pad game mechanics before adding actions.

## Deployment
Back up the existing `scriptbot/auto_queue.py`, replace with this version, restart the bot service when no generation is in progress, and run Generate from the lobby. Check `Reached pad survey: ... interaction details=...` on a failed queue. Revert the single source file if incompatible.

## Tests
Six focused survey tests passed and code compiled. Full discovery executed 272 tests with three unrelated import errors from absent optional dependencies (`discord.py`, `lupa`). Live VPS/UGPhone test not performed.
