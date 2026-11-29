# ScriptBot — Game Mechanics Picker Release

This change replaces the previous first-guess potential-feature list with a conservative, ranked game-goal planner.

## What it does
- Uses the selected game's title and up to 512 client-visible inventory records to derive potential gameplay goals, not executable remote contracts.
- Prioritizes concrete ProximityPrompt, ClickDetector, and Tool clues over generic RemoteEvent names.
- Groups repeated object names into one goal while preserving exact supporting paths for investigation.
- Filters internal names such as `Remotes`, `Request Data`, `Open Screen`, and `UI Open` from goal suggestions.
- Keeps raw discovered objects available after the suggested goals, with exact paths retained when a user selects an item.
- Keeps the five-selection limit, current-session validation, existing generation evidence gates, and optional public-source goal suggestions.
- Does not execute third-party code or fire any gameplay remotes during discovery.

## Example, not a hardcoded game profile
For `Sweep The Moon`, a title-derived potential goal is `Investigate sweep moon`; the game name alone is **not** evidence that an automated sweeping mechanic exists. A Claim ProximityPrompt may produce `Investigate claim interaction`. These are hypotheses for investigation, not guaranteed working features.

## Limitations
- No gameplay semantic proof is possible from names and paths alone.
- False negatives and low-quality nouns are possible. Ranking quality must be evaluated on real inventories from different games.
- Automatic implementation still needs observed call contracts and safe outcome verification.
- The complete Discord/UGPhone environment was not available for live testing.

## Deployment
1. Make a backup of your live ScriptBot directory, `.env` and `data/`.
2. Compare the packaged source against the version running on the VPS; **do not blindly overwrite newer production changes**.
3. With no active generation running, deploy `feature_picker.py` and the new `game_mechanics.py` using your existing safe staging/deployment workflow.
4. Run `python -m unittest -v test_game_mechanics` from the ScriptBot directory.
5. Restart `scriptbot.service` only when idle. Request a blank Generate for a game and check that potential goals are displayed above raw objects.
6. If behavior regresses, restore the two source files and restart the service while idle.

## Verification in this environment
- `python -m unittest -v test_game_mechanics`: 5 passed.
- `python -m unittest discover -p 'test_*.py' -q`: 41 passed (only tests discoverable as unittest in this environment).
- Python compilation: passed.
- No live VPS or UGPhone operation was performed.
