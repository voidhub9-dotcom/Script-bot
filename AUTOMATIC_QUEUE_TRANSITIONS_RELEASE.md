# Automatic Lobby → Gameplay Transition (candidate)

When a client inventory strongly resembles a lobby, the blank feature picker and the generation gather path now attempt **one** bounded queue navigation before investigating features.

1. Verify the client belongs to the selected Roblox universe.
2. Identify a high-confidence PLAY/JOIN/QUEUE pad from the live Workspace, with proximity and ambiguity checks.
3. Use ordinary `Humanoid:MoveTo` toward the pad. No remote invocation, fabricated teleport destination, character CFrame changes, purchases or interactions with reserved pads.
4. Poll MCP for a live client, validating `game.GameId` and a changed `game.PlaceId`. Re-select a client and scan that place without requiring a second Generate click.
5. If no reliable pad or transition exists, stop with a specific warning. Never substitute lobby UI objects as working gameplay features.

### Limits

This is a **bounded best-effort navigation attempt**, not autonomous vision or pathfinding. Some queue pads are unlabelled, non-collidable, obstructed, require a particular interaction, party size or queue countdown, or use coordinates unrelated to their sign. Those cases are not solved. The MCP connector must automatically reattach in the destination place; if it doesn't, the bot cannot scan it until it reconnects. No live UGPhone/Roblox test was performed. Up to 110 seconds are spent waiting for a same-universe transition, on top of the initial scan.

The code only navigates within a session the user already selected; it does not guess or force an unknown destination. This is not a guarantee of game compatibility and may contravene a game's automation rules.

### Deployment

Back up your current VPS `scriptbot` tree and deploy the **whole ZIP** consistently. Check your `.env` and installed dependencies first; do not overwrite production secrets. Test with a private test server if possible, including a lobby with ambiguous PLAY pads, a non-lobby game, and a teleport where the executor reconnects. Roll back to the previous full ZIP on unexpected behavior.
