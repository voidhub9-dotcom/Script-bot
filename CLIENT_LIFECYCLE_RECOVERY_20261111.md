# ScriptBot Client Lifecycle Readiness — 2026-11-11

This release is based on `scriptbot_evidence_guided_repair_20261111.zip`.

## Corrected behavior

- Read-only readiness now checks `list-clients` before requesting a current-session fingerprint, when the registry tool is available.
- An empty registered-client list produces `no_registered_client` instead of the ambiguous `inspection_returned_error`. No inspection call is dispatched in that state.
- An inspection error is safely classified as `client_unavailable`, `inspection_timeout`, `inspection_session_expired`, or `inspection_handler_error`, without leaking the original MCP message.
- A transient inspection failure can be re-probed **once** on a new MCP connection, within the same short deadline. A wrong-game identity is **not** retried.
- Presence is diagnostic only: a registry entry is never sufficient to mark the game ready. Only a complete live fingerprint can do that.
- No generated Lua, executor replays, client selection, process restarts or gameplay actions are performed during readiness probing.

## Deployment on Oracle Linux

1. Back up your existing project, `.env`, `.venv`, and `data/` directory and stop the service.
2. Extract the patch to a **different** directory.
3. Run `python3 apply_patch.py --target /path/to/your/scriptbot` for a dry run.
4. If the baseline hashes match, run `python3 apply_patch.py --target /path/to/your/scriptbot --apply`.
5. Start the service, then run:

```sh
.venv/bin/python bot.py --check
.venv/bin/python production_readiness.py --live --target-place 104013333584382 --json
```

The installer refuses to overwrite changed baseline files. It does not edit live data or credentials.

## Limitations

This is a Python-side diagnostics and safe retry change. It does **not** relaunch Roblox, fix an actually expired bridge registry session, recreate the Android client, or repair a broken bridge inspection handler. Those require the Node bridge / UGPhone companion source and real device tests. A registry entry may be stale, so a passing client-presence field is never interpreted as gameplay confirmation. The optional live probe has not been run here.
