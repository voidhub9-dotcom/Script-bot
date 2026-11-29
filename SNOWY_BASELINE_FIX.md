# Snowy baseline fix

This patch addresses repeated `cannot establish clean Snowy readiness baseline` failures before generated Lua executes.

- Reads a tagged `SB_SNOWY_STATE:` value so wrapped MCP results can be interpreted reliably; maintains support for raw `nil`/`function` values.
- If cleanup leaves a live hook, identifies it as stale readiness state.
- If the bridge returns an unrecognized response, identifies it as a probe/bridge failure, **never** a passing baseline.
- Stops retrying generation on either infrastructure failure to avoid wasting paid OpenRouter calls.

## Install safely

1. Ensure no generation is running. Back up `/home/ubuntu/scriptbot` and your `.env`.
2. Copy in the updated source, preserving `.env` and `data/`.
3. Run `.venv/bin/python -m unittest discover -s tests -p 'test_snowy_baseline.py' -v`.
4. Restart `scriptbot.service` only after current jobs finish.

If failure persists, check the client is connected through the executor and `get-data-by-code` returns usable values. In the executor, a safe diagnostic is:

```lua
print('snowy hook type:', type(getgenv().SnowyStudiosUnload))
```

Expected before generation is `nil`. If `function`, the previous script's hook persists; perform controlled unload or reconnect the executor. Never disable the baseline guard to force a pass.
