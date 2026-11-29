# ScriptBot: OpenRouter provider resilience update — 2026-11-08

This is a **source release to stage and test**, not proof of live UGPhone/OpenRouter functionality. It builds on `scriptbot_feature_verification_v2_20261108.zip`. It does not modify the Node bridge, JoinKeeper, game switching, verification gates, or delivery contract.

## Problems addressed

- Multiple `provider network failure: TimeoutError` failures during long Luau generation; the previous non-streaming HTTP request waited for a complete answer and had a 180-second overall timeout.
- `openrouter returned Lua that did not meet the output contract` did not identify the missing Snowy UI / cleanup requirements.
- A timed-out endpoint was retried on later attempts without a cooldown.

## Changes

1. **SSE streaming for OpenRouter** enabled by default (`OPENROUTER_STREAM=1`): consumes code incrementally, understands keepalive comments, usage events and `[DONE]`, tolerates a provider returning JSON instead, and rejects missing/failed completion signals. This is not token streaming into Discord; the delivery remains behind strict gates.
2. **Configurable longer deadline:** 420 seconds by default for longer scripts. A separate socket-idle timeout prevents waiting the entire deadline when no data arrives. Your existing `.env` wins over defaults, so set `REQUEST_TIMEOUT=420` explicitly to enable this on a previously configured VPS.
3. **Provider circuit cooldowns:** slow/stalled endpoint 120 seconds, temporary 5xx/connection failure 60 seconds, and existing 429 policy unchanged. If all configured endpoints fail, ScriptBot stops this run instead of repeatedly consuming attempts.
4. **Better contract diagnostics:** the error lists up to 3 concrete structural blockers from the submitted model response, such as missing Snowy library or missing window. A malformed script is never delivered.
5. **Incomplete length responses:** `finish_reason=length` is passed to the existing bounded continuation path even if a model emits a closing code fence at the token limit. This is still subject to full checks before delivery.
6. **Billing visibility:** report usage when OpenRouter provides it; a network timeout records **unknown cost**, not falsely `$0`.
7. **Offline tests:** SSE parsing, usage, incomplete output, fallback, timeouts, missing contract items, and HTTP 503 handling in `tests/test_provider_streaming.py`.

## Environment to review (do not paste your key in a chat)

```dotenv
FREEBUFF_CLI=0
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_FALLBACK_MODELS=nvidia/nemotron-3-ultra-550b-a55b:free
OPENROUTER_STREAM=1
REQUEST_TIMEOUT=420
MONTHLY_API_BUDGET_USD=8.00
MAX_API_REQUESTS_PER_RUN=16
```

Keep the existing `OPENROUTER_API_KEY` in the live private `.env`. Free fallback models are rate-limited and may be unavailable; pick a paid fallback if reliability is more important than zero token cost. Check current model IDs, pricing and credit controls in OpenRouter's dashboard.

### Deployment safety

1. Extract into a new staging folder and compare with the current VPS code. Preserve more recent changes; this archive is based specifically on the feature-verification V2 ZIP.
2. Run `python -m unittest discover -s tests -p 'test_provider_streaming.py' -q` and the other focused checks. The optional full suite includes a slow live-verifier simulation.
3. `python deploy/check_provider_settings.py` is read-only and prints no secrets. No model credits are used.
4. When idle, use the existing `deploy/deploy_release.sh` dry-run and apply steps; it backs up and preserves `.env`, `.venv`, and `data/`. **Never restart an active generation.**
5. Set the new `.env` settings, then restart `scriptbot.service`. `python deploy/check_provider_settings.py` should show streaming on and timeout 420. Watch `journalctl -u scriptbot.service -f` in a separate terminal without posting private logs containing tokens.
6. Make one controlled generation. Confirm either a verified `.lua` delivery or a specific failure without repeated timeouts. Check the actual credits spent in OpenRouter's Activity tab.
7. If anything regresses, restore the source backup created by `deploy_release.sh` and restart only when the bot is idle.

### Remaining limits

- SSE does not guarantee an upstream model will be healthy, fast, or good at Luau; a request may still fail. An interrupted stream never passes as a finished script.
- Model output that fails structural checks should be retried only within configured budget and attempt limits.
- The API may not report billing for timeouts or dropped connections. Use a **hard OpenRouter per-key limit** as well as the local soft budget.
- Startup verification and static feature audits do not certify every gameplay action; game-specific behavioral tests are still required.
