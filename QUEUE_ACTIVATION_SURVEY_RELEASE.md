# Queue Activation Evidence Survey — 2026-11-10

## Why
The previously recorded failure (`activation-unconfirmed`, `reached=1`, distance=0, no visible PlayerGui choices) proves that navigation reached a candidate part but **not** that matchmaking started. Other queue games may require world-space menu selections, touch-triggered server logic, an occupied pad, or a team-size choice.

## Changes
- Save the exact candidate part associated with each queue attempt in its in-session state.
- At failure, ask the active connected client for a **read-only** bounded survey of that part and its containing model: enabled prompt count, click detector count, touch transmitter count, world-space GUI count, touch/collision flags, player-over-pad check, and up to three short nearby UI labels.
- Report the results separately from queue status to distinguish a likely decorative part from missed world-space UI.
- No remote invocation, no arbitrary downloaded code, no unsafe purchase clicks, no guessed teleport destination. Verified same-universe PlaceId change remains necessary.

## Limits
The survey does not prove a Touch event is server-authored or activated, and it cannot identify game-specific queue logic without observing the live client's actual interaction. A `TouchTransmitter` may be absent even where server scripts use Touched. Its absence is not proof that no touch handler exists. No live UGPhone/VPS test was available.

## Deployment
Back up current installation. Replace Python source files with those in this archive, preserving `.env`, service units and persistent state. Restart service outside an active run. Test Generate in lobby, then inspect new `Reached pad survey:` line. If activation remains unconfirmed, capture a screenshot of the queue UI or a recorded player interaction from the client before attempting additional automation.
