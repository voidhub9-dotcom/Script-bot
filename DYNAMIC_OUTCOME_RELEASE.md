# ScriptBot dynamic OFF/ON outcome comparison (2026-11-09)

This release builds on Controlled Outcomes. It retains the original `/featurebefore` and `/featureafter` commands and adds an opt-in, **read-only, within-session OFF/ON comparison** with no fixed money/stat feature whitelist.

## Commands

In a Discord game channel containing a saved script, with the correct executor connected:

1. Leave the control OFF and run `/featureoffstart NUMBER`.
2. Let the game run normally for at least 5 seconds (20–60 seconds recommended); run `/featureoffend NUMBER`.
3. Enable the same control manually if safe, then run `/featureonstart NUMBER`.
4. Let the feature run for a similar amount of time; run `/featureonend NUMBER`.

The result reports per-second numeric rates under OFF and ON conditions, their difference, and observed boolean state transitions. For example, if background currency grows at 100/second with the feature OFF and still at 100/second with it ON, the rate difference is **0**, not a successful feature verification. Captures must come from the same place, server job, script SHA-256, channel and feature ID, in that exact order. Each timed window must span 5–300 seconds, and the entire experiment is limited to 20 minutes. Results are saved under `data/outcome_observations/` using the exact feature/script identity.

## Measurements

The bounded read-only sample now includes, when present and within transport size constraints:
- Numeric/boolean `leaderstats` values, named `Stat.<name>`
- Numeric/boolean LocalPlayer attributes, named `Attr.<name>`
- Humanoid `Health` and configured `WalkSpeed`, named `Hum.Health` and `Hum.WalkSpeed`

Only up to 16 metrics are captured, with compact responses restricted to about 475 bytes to avoid connector truncation; some metrics may be omitted. Names are sorted for consistency. `WalkSpeed` is a configured humanoid property, **not** a direct measurement of real traveled distance. Other objects (inventory, GUI, NPC health, server-only state, arbitrary game mechanics) remain outside this sensor. The monitoring code does **not** fire remotes, purchase, sell, teleport, or toggle a control.

## Interpretation and limits

- An OFF/ON rate difference is **comparative evidence**, not causal proof or a guarantee of correct gameplay.
- Compare similarly long windows, keep other upgrades/actions constant, avoid resets, and repeat trials. Income rates may change naturally due to other players, stage progression, multipliers and server lag.
- A zero difference does not show a feature is broken when its intended outcome is not included in observed metrics.
- Missing metrics yield an inconclusive result. Boolean changes are shown as transitions, not numeric rates.
- No automatic behavior verification, game-wide remote extraction, or new generation gate is enabled by this release.

## Deployment

Stage this ZIP against the currently deployed source; compare the Discord, outcome and deployment files before applying. Preserve `.env`, `.venv`, `data/`, bridge, current UGPhone configuration and any newer local modifications. Do not restart an active generation. Deploy the Python changes only, restart ScriptBot after the old run is idle, confirm the new slash commands register, and test with a harmless feature. Roll back the previous Python source snapshot if registration or monitoring fails. No VPS or UGPhone live tests were performed for this release.
