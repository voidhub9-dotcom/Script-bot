# Feature Picker Clarity Fix

This patch is based on `scriptbot_interactive_feature_picker_20261109.zip`.

## Improvements
- Identically named discoveries are now distinguished with parent-path context and a stable hash when needed.
- Dropdown descriptions expose the object class and parent hierarchy, explicitly marking behavior unknown.
- Confirmed selections retain **exact object paths and classes** in Qwen's task context instead of collapsing selections into ambiguous labels.
- Shorter mobile dropdown header and placeholder text.
- Selected paths are explicitly marked as untrusted metadata, not proof that an invocation works.

No changes to Android, game switching, MCP routing, OpenRouter configuration, or verification gates.

## Testing
- 7 picker unit tests passed, including two new duplicate-path regressions.
- `feature_picker.py` and `discord_app.py` compile.
- Live Discord Components V2 rendering is not tested here; Discord mobile controls part of the native select overlay.

## Deploy
Stage against the actual VPS source. If the live source is otherwise equivalent, deploy only `feature_picker.py` and the `FeaturePickerView` changes in `discord_app.py`. Preserve `.env`, `.venv`, `data/`, and all working phone/bridge components. Do not restart an active generation; back up the source and run the bundled tests before restart.
