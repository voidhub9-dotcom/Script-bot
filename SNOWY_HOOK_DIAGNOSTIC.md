# Snowy unload hook diagnostic

The reported live result (`execution probe ok`, `script loaded`, clean console and soak, but `Snowy unload hook not callable after execution`) suggests an environment mismatch or missing runtime cleanup registration, not an OpenRouter failure.

**Version warning:** The source in this ZIP does not emit the exact error message `Snowy unload hook not callable after execution`. The VPS may be running another revision. Check `sudo systemctl cat scriptbot.service` and compare `/home/ubuntu/scriptbot/pipeline.py` with this archive before deploying any replacements.

After an active run finishes, test the bridge and **active game client**:

```
cd /home/ubuntu/scriptbot
.venv/bin/python deploy/diagnose_snowy_hook.py
```

The diagnostic reads the active place and Snowy hook type, then executes a temporary marker assignment via the bridge's `execute` tool and reads it via `get-data-by-code`. It removes the marker afterward. It does **not** load an AI script, teleport, or change game state.

* `PASS ... share same live getgenv()` plus hook `nil`: The script did not register a callable unload hook in the observed environment. Inspect the actual generated script and initialization path. A syntactic `getgenv().SnowyStudiosUnload = ...` assignment alone does not prove it was executed.
* `FAIL ... not visible`: `execute` and `get-data-by-code` may use separate executor sessions/environments, or the execute tool did not actually run the command. Check connector and active client binding. Do not bypass the hook check.
* Hook `function` while verification says missing: inspect live VPS script version and response parsing before additional generations.

The diagnostic uses the currently active client. Make sure the correct UGPhone executor is selected before running it. Do not share `.env` or tokens.
