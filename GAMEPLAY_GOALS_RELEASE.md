# Gameplay goal planning & session-bound selection

## Changes
- Adds reusable `gameplay_goal_planner.py`: derives ranked *hypotheses* from the public Roblox universe description, game title, and current connected gameplay-place objects. No game-specific place IDs or executable remote guesses.
- The picker prioritizes recognizable gameplay goals (e.g. sweep, empty canister, upgrade, conveyor management) ahead of raw technical objects; known generic `Open Screen`-type ideas are suppressed.
- Roblox resolver retains the official universe description where available. Unavailable descriptions do not block the picker.
- Every selected item is tagged with the observed gameplay PlaceId and server JobId. Generation refuses stale or cross-session selections instead of silently using lobby or old-server objects.
- Existing remote contract, runtime audit, outcome observation, and feature fulfillment gates remain unchanged. A discovered goal is not automatically implementable or proven.

## Live test plan
1. Back up the deployed ScriptBot folder and preserve .env, data and MCP/JoinKeeper versions.
2. Test from the Sweep The Moon lobby. A successful queue should lead to a new live PlaceId and the destination picker should show ranked goal hypotheses.
3. Select one gameplay goal. Confirm the generation run binds evidence to the destination PlaceId/JobId, and that unobserved remote calls remain blocked.
4. Switch Roblox server after the picker is displayed; a stale selection must be rejected with a rescan message.
5. Test on a second unrelated Roblox game, including a numeric place ID with missing public description.
6. Inspect the feature audit and outcome report: a successful UI launch does not establish successful gameplay automation.

## Limits
- No access to the live UGPhone or VPS in this build; actual gameplay effects have not been established.
- The planner suggests investigation goals. It does not reverse-engineer remotes, run public scripts, or bypass server restrictions.
- The existing outcome system records client-visible before/after signals; those signals alone cannot prove causality.
- If generation lacks exact current-session call signatures, ScriptBot will still refuse unsupported automation instead of inventing a working feature.
