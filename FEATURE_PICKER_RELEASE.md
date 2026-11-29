# ScriptBot — Interactive Feature Picker

## Behavior

When the user leaves the feature input blank and clicks **Generate** in `/menu`:

1. The bot publishes the requested place for JoinKeeper and waits for the matching executor.
2. It performs a **read-only, no-model** scan of current-session client-visible game metadata, including the bounded adaptive investigator.
3. It displays up to 25 candidate objects (remote objects, tools and interactables) in a Discord multi-select picker.
4. The user chooses **1–5** candidates and clicks **Generate selected**. Only then does the normal paid AI generation/verification pipeline start.
5. The existing validation still decides whether the requested actions can be implemented. A discovered name does **not** prove an action or its argument schema, and the bot may still reject unsupported requests.

An empty scan gives a clear explanation rather than generating a silently empty UI. A selection is user-bound, expires after five minutes, and is invalidated if the selected game/request ID changes. No model credits are used by feature discovery itself.

Explicit feature requests continue down the existing generation path. No Android code or MCP bridge is modified. Existing Discord game-channel Fix/Update/Re-verify/Stop buttons are unchanged.

## Deployment

Changes relative to `scriptbot_adaptive_investigation_20261109.zip`:

- `feature_picker.py` (new)
- `pipeline.py`
- `discord_app.py`
- `tests/test_feature_picker.py` (new)

Compare these against the live VPS copy before applying. Preserve `.env`, `data`, `.venv`, the Node bridge and Android applications. Back up the live source. Do not restart while a generation is active. A staged rollback can restore the previous `pipeline.py` and `discord_app.py`, and remove the new module.

The picker requires the existing `discord.py` version supporting `LayoutView`, `Container` and `TextDisplay`. Build/install dependencies into the VPS virtual environment only after reviewing the pinned requirements.

## Validation

- 202 available tests passed, including 5 new picker tests.
- Source compilation passed.
- Discord UI runtime tests could not be executed in this environment because `discord.py` is not installed.
- Real UGPhone, MCP discovery and Discord interactions are **not yet live-tested**.

## Acceptance check

With UGPhone connected to Game A: leave the feature field blank, click Generate, wait for the list, select 2 candidates, confirm, then check the generated request and final report. Repeat with Game B and verify an old Game A picker refuses confirmation. Test Cancel, empty discovery and explicit user-entered feature. None of these picker operations should contact OpenRouter until confirmed.
