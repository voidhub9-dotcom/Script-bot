# ScriptBot: 429 fallback and Lua runtime diagnostics

This package updates the uploaded ScriptBot source snapshot from 2026-11-07 23:37.
It does NOT change the separate MCP Node bridge or JoinKeeper APK.

## Changes

- On a provider 429, distinguish upstream rate limiting from exhausted credits; honor `Retry-After` if returned and apply a per-model cooldown for the running bot process.
- Configure independent OpenRouter fallback models with `OPENROUTER_FALLBACK_MODELS`; use the same OpenRouter key and give each model its own cooldown. Fallback calls can incur token fees.
- If every model is rate-limited, stop the current generation rather than wasting the remaining attempts. It is not a queued automatic retry; manually retry once limits clear.
- On failed live verification, save *the exact generated candidate* under `data/failed_candidates/<place-id>/<timestamp>_<id>_attempt<N>.lua` and paired `.diagnostics.txt`. Failed candidates are never sent as successful deliverables.
- Extract the Lua line number (`:451:`, for example) from the console and supply +/-8 numbered source lines to the next model repair prompt. This does not automatically fix unknown nil calls; it gives the model exact evidence.
- Existing per-game locks, verification requirements and successful `.lua` delivery remain in place.

## Configuration (on Oracle VPS, preserve existing secrets)

```dotenv
FREEBUFF_CLI=0
OPENROUTER_API_KEY=<your-existing-private-key>
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_FALLBACK_MODELS=nvidia/nemotron-3-ultra-550b-a55b:free
```

Models may change availability; check the OpenRouter model catalog before configuring. The fallback model is only tried after primary failure, not used for every request. Paid models in the fallback list may cost money. Never post your API key in Discord, screenshots, or logs.

## Safe deployment

1. Stop active generation via Discord Stop and check for any live model process. Do not restart mid-run.
2. Back up your current bot and copy the ZIP to the VPS (e.g. `/home/ubuntu/scriptbot_upgrade.zip`).
3. Unzip to a **new staging directory**, not on top of production. Keep `.env` and `data/` from production. Copy updated `config.py`, `llm.py`, `pipeline.py`, and tests into production; optionally copy this README and deploy scripts. Do not overwrite the running production `.env` or `data/`.
4. In `/home/ubuntu/scriptbot/.env`, set `OPENROUTER_FALLBACK_MODELS` with the desired model IDs. Use a single fallback at first.
5. From bot directory: `.venv/bin/python -m compileall -q config.py llm.py pipeline.py` then run `.venv/bin/python -m unittest discover -s tests -p 'test_rate_limit_diagnostics.py' -q` (after copying tests).
6. Restart when idle: `sudo systemctl restart scriptbot.service` and inspect `sudo journalctl -u scriptbot.service -n 80 --no-pager`.
7. Generate once; if verification fails, inspect the `.diagnostics.txt` file alongside the failed Lua and confirm the model is switched only if the primary is throttled.

## Rollback

Restore backed-up `config.py`, `llm.py`, `pipeline.py`, then restart when idle. Keep `.env`, session and script data intact.

## Limitations

- All changes were validated offline and with simulated verification; they have not been deployed to the VPS or tested in a live Roblox client.
- An executor traceback can occasionally report a line in a wrapper rather than the candidate; inspect the saved Lua before trusting the suggested line number.
- A clean startup does not prove every GUI feature is functionally correct.
