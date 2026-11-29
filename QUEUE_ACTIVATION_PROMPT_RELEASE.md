# Queue activation and prompt investigation patch — 2026-11-10

Based on the Queue Pathfinding release. This patch addresses a repeated pattern: one pad is reached, yet the bot continues to far-away candidates and reports navigation stalls. 

## Changes
- `auto_queue.py`: after reaching a pad and waiting for queue activation, preserve the relevant outcome rather than switching to another, possibly unreachable candidate (unless the avatar visibly leaves the pad). A reached pad with no verified teleport reports `activation-unconfirmed`.
- If PlayerGui offers no eligible queue control, inspect **nearby observed public queue ProximityPrompt objects**, and activate at most one non-ambiguous public Play/Join prompt via the client prompt API. No RemoteEvent/RemoteFunction guessing. Avoid private/VIP/shop/purchase labels.
- `pipeline.py`: treat `activation-unconfirmed` and `prompt-ambiguous` as terminal investigation results, with diagnostic state. No false teleport success.
- New regression tests in `tests/test_queue_prompt_activation.py`.

## Important limits
- This does not prove a successful queue or teleport on UGPhone. Some games require touch triggers, world-space buttons that are not ProximityPrompt, or server-approved matchmaking interactions.
- Live confirmation is mandatory; a pad contact or prompt attempt alone does not mean the destination PlaceId changed.
- Existing other-game and Android behavior should be validated in staging before production rollout.

## Deployment
Back up the current VPS `scriptbot` folder and `.env`. Update the source files from the archive and preserve the `.env` configuration; restart your bot service only when no generation is in progress. Roll back if the new prompt interactions behave unexpectedly. Check Discord's final queue diagnostics for `activation-unconfirmed` or `prompt-ambiguous`.
