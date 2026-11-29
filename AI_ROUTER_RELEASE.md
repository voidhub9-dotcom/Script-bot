# ScriptBot – Intelligent AI Routing Candidate

## What changed

- Default model is `qwen/qwen3-coder-next` in `Config` and `.env.example`.
- **Removed Nemotron from the default fallbacks**. No automatic backup is enabled unless explicitly configured.
- `OPENROUTER_REPAIR_MODEL=` allows a dedicated, *explicitly chosen* paid or free repair endpoint. Leave empty to use Qwen for both roles.
- Quality router ranks **only endpoints you configure**, separately for initial generation and repair, after accumulating at least five attempts per model/role. With no history, configured order is preserved, except an explicitly designated repair model gets priority on repairs.
- `data/model_quality.json` records accepted *structural* responses, contract rejects, 429s, timeouts, unavailable providers, other model errors, and elapsed time. It stores no prompts, Lua source, token secrets, or account identifiers.
- Only the structural contract is used to score a model, **not** whether Roblox gameplay genuinely works. Continuations stay on the original model. Existing spending controls and provider usage ledger remain in place.
- Inspect locally without API calls: `.venv/bin/python deploy/model_quality_report.py`.

## Example settings (do not paste over your existing `.env`)

```dotenv
FREEBUFF_CLI=0
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_FALLBACK_MODELS=
OPENROUTER_REPAIR_MODEL=
QUALITY_ROUTER_ENABLED=1
MAX_API_REQUESTS_PER_RUN=8
```

## Deployment

1. Wait until no generation is active. Backup current source and `.env` without publishing secrets.
2. Compare these **five files** with your live VPS tree: `config.py`, `llm.py`, `pipeline.py`, `model_router.py` (new), `deploy/model_quality_report.py` (new). This release also adds tests and updates `.env.example`.
3. Stage the source without overwriting your `.env`, `.venv`, `data/`, bridge, or Android assets.
4. Run `python -m compileall -q config.py llm.py pipeline.py model_router.py` and `python -m pytest -q tests/test_model_quality_router.py tests/test_openrouter.py` from the root.
5. Only after confirming no active FreeBuff/OpenRouter generation, restart `scriptbot.service`. Validate Discord `/costs`, a single controlled generation, and `deploy/model_quality_report.py`.
6. If a regression appears, roll back the source from the backup and restart the service while idle. `data/model_quality.json` can remain: it does not affect the disabled router.

## Validation limits

200 locally runnable Python tests passed. The complete test collection was blocked by missing `discord.py` and `lupa` dependencies in this environment. No real API calls, VPS deployments, or UGPhone tests were performed. Live automation and gameplay behavior remain unverified.
