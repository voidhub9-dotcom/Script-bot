# ScriptBot — Multi-Pad Queue Selection

## Problem
A lobby may contain several valid public PLAY pads, plus reserved/private match pads. Previous `auto_queue.py` aborted with `ambiguous-pads` when two candidates had nearly equal scores.

## Change
- Score visible PLAY/JOIN text anchored above or near a physical floor pad, even when the text and pad are in separate models.
- Reject reserved/private/VIP/shop/purchase areas when indicated by either object names or nearby signs.
- Prefer public PLAY pads, then the nearest comparable pad, breaking remaining ties by stable full path.
- Approach the selected pad using ordinary `Humanoid:MoveTo`, without invoking unknown remotes or changing character CFrame.
- Keep verification strict: standing on a pad is *not* a confirmed teleport. Destination PlaceId and universe membership must be confirmed by the existing pipeline.

## Limitations
This is a heuristic, not computer vision or pathfinding. A game can use nonstandard labels, distant/embedded signs, party requirements, obstacle-heavy maps, invisible triggers, or different queue semantics. It may choose the wrong public PLAY pad. The scanner has strict work limits, and may fail to discover a suitable pad. No live UGPhone/VPS teleport has been tested.

## Deployment
Back up your existing ScriptBot installation. Replace `auto_queue.py` in your existing ScriptBot deployment, preserving your `.env` and MCP bridge. Restart the bot service only when no generation is in progress. Verify in a test channel with a game that has multiple public queue pads; confirm the actual destination PlaceId and universe before relying on this workflow. Revert the file from backup to roll back.

## Validation
19 existing focused queue/transition tests passed before the last guard adjustment. The broader suite then ran 235 tests with 3 import errors (discord/lupa dependencies missing); new multi-pad regression tests were among the runnable checks. Source compilation and archive integrity checked during packaging.
