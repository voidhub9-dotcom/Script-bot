# Potential Gameplay Feature Suggestions — staging update

## What changed

When Generate has no feature request, the Discord picker includes **potential gameplay goals** inferred from the current game's title and discovered client-visible object names, before the raw observed objects. For example, a game titled "Mog to Steal an Egg" can offer "Potential: Auto Steal Egg". This does not mean the bot has verified how egg theft works.

The suggestion system is game-agnostic: it combines common action verbs with nouns extracted from per-game titles and current-session objects. It contains no catalog of Roblox game titles or per-game remote scripts. It is intentionally conservative and may miss mechanics that cannot be inferred from names; it cannot promise every possible feature in every game.

Each selection carries a distinct kind: `potential_feature_goal` (hypothesis, with any exact supporting object paths) or `observed_object` (exact path and class). The selection prompt explicitly forbids assuming a feature is possible based only on its name. The existing remote-evidence, Snowy, fulfillment, and live checks still apply. No new OpenRouter calls are made just to show the picker.

## Files changed

- `feature_picker.py` — dynamic potential-goal proposals and typed selection payload.
- `pipeline.py` — supplies game name and scan to the combined picker.
- `discord_app.py` — distinguishes candidate ideas from objects in mobile picker.
- `tests/test_feature_picker.py` — additional tests for generalized suggestions and evidence isolation.

## Validation

191 runnable `unittest` tests passed, including 12 picker tests. Python compilation passed. The test modules `test_dashboard`, `test_ui`, and `test_review_regressions` could not be run here because discord.py / lupa are unavailable. No VPS, Discord interaction, or UGPhone test has been performed.

## Deployment

1. Compare these files with the currently deployed code. Back up the installation and keep `.env`, `.venv`, `data`, and the working Android/bridge components.
2. Deploy Python source changes while idle, without restarting an active generation.
3. Run the picker tests on the VPS and restart the bot after confirming idle.
4. In a game channel, press Generate with the feature field blank. Verify proposal vs observed-object labels, select a hypothesis, confirm it uses Qwen and the existing evidence/verification checks, and ensure failures never appear as verified features.
5. Roll back the four files if Discord's mobile select interaction fails or source versions conflict.

This is a staging update, not live production certification.
