# ScriptBot — Provider Contract Recovery Patch (2026-11-08)

## What this fixes

The provider can respond with a large or malformed Luau candidate, such as an
unsupported Snowy `:Set()` call, empty callback, absent Snowy initialization,
or an incomplete reply. The prior provider chain reported only a generic
`ProviderContractError`, discarding the actual rejected source and preventing
subsequent attempts from receiving actionable repair evidence.

This release:

1. Keeps the best rejected provider candidate and its precise contract findings
   **privately** in the provider exception; never delivers rejected code.
2. Preserves the failed Lua to existing failed-candidate storage and includes
   contract findings and bounded source in a targeted retry prompt.
3. Makes continuations stay with the original model (task-scoped), so a partial
   Nemotron file is never silently continued by an unrelated model.
4. Requests compact, complete scripts; the SSE reader stops an excessively
   large response at 125,000 characters and records unknown billable usage.
5. Adds a static check for unsupported `:Set/:Update/:Get` on Snowy Window,
   Tab, Section, Label, or Button results.
6. Keeps the existing feature audit, startup verification, budget controls,
   Discord delivery, MCP, and game switching unchanged.

## Provider configuration

In `/home/ubuntu/scriptbot/.env` (keep your existing real API key secret):

```
FREEBUFF_CLI=0
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_STREAM=1
REQUEST_TIMEOUT=420
```

If the free Nemotron fallback repeatedly fails code-contract checks, temporarily
remove it from `OPENROUTER_FALLBACK_MODELS` rather than paying for multiple
iterations of invalid code. This is a model-quality choice, not a network fix.
Use your OpenRouter dashboard to set a per-key **hard spend limit**; the local
monthly budget is only a soft guard.

## Safe deployment (do not overwrite a newer live version blindly)

This patch was built against `scriptbot_provider_resilience_20261108.zip`.
There may be newer files on the running VPS. **Check the diff before applying**.

From your computer, upload `scriptbot_provider_contract_fix.patch` to the VPS,
then run on the VPS:

```
cd /home/ubuntu
ps -eo etimes,cmd | grep '[f]reebuff' || true
sudo systemctl status scriptbot.service --no-pager
cp -a /home/ubuntu/scriptbot /home/ubuntu/scriptbot-backup-contract-$(date -u +%Y%m%dT%H%M%SZ)
patch --dry-run -p1 < /path/to/scriptbot_provider_contract_fix.patch
```

If `patch --dry-run` fails, **STOP**; compare and merge the changed `llm.py`
and `pipeline.py` with your live source. Do not force the patch, and never
replace `.env`, `.venv`, `data/`, your Node bridge, or JoinKeeper APK.

Only when there is **no active generation**, and dry-run succeeds:

```
cd /home/ubuntu
patch -p1 < /path/to/scriptbot_provider_contract_fix.patch
cd /home/ubuntu/scriptbot
.venv/bin/python -m compileall -q llm.py pipeline.py
# If deploying the new tests too:
.venv/bin/python -m unittest discover -s tests -p 'test_contract_recovery_v2.py' -q
sudo systemctl restart scriptbot.service
sudo journalctl -u scriptbot.service -n 60 --no-pager
```

Use the existing release's rollback instructions to restore the backup if
post-deploy verification fails.

## Verification caveat

Offline regression results do not establish live OpenRouter or Roblox success.
Run one controlled Discord generation and confirm the correct game, a complete
Snowy file, live startup verification, and successful delivery. Code/UI checks
cannot guarantee feature behavior in arbitrary games.
