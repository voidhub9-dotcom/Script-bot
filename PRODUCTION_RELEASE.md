# ScriptBot reliability release — 2026-11-08

## Status and scope

**Offline testable release candidate, not live production-certified.** This package updates the Python ScriptBot. It does **not** include the Node MCP bridge, Cloudflare tunnel service, Delta executor, or JoinKeeper APK. Those require live validation on your infrastructure.

### Changes

- Corrected the MCP mocked `get-data-by-code` serialization in `tests/test_mcp.py` and verified the observed remote-call evidence reaches the prompt.
- Live verifier **must** see a clean baseline, no new errors, a correct place ID, a **callable `SnowyStudiosUnload`**, and a new ScreenGui. A GUI alone no longer passes. A successful verdict is **UI startup verified, not functional behavior verified**.
- Console error events now preserve nearby stack frames, without falsely counting `Stack Begin` and `Stack End` as separate errors. Repeated newly introduced errors remain visible.
- Failed candidate `.lua` files and diagnostic excerpts are kept in `data/failed_candidates/<place-id>/`. Structural, preflight, and live failures are preserved. Only the newest 40 per game remain; files are written atomically.
- MCP preflight before model generation, plus an in-process infrastructure circuit breaker. Broken bridge/console/hook probes stop further paid requests.
- Local API request cap per run and a month-to-date soft spending ceiling. Provider-reported cost/tokens are persisted in `data/usage.sqlite3`, including malformed model replies. Missing costs are explicitly marked **unknown**. The private `/costs` command and `deploy/cost_report.py` display metrics.
- OpenRouter requests ask for `usage: {"include": true}`. BudgetExceeded is terminal and cannot be bypassed by fallback providers.
- Deep recon aborts an unsupported probe early, instead of spending ~12 seconds polling subsequent sections.

### Things this release CANNOT guarantee

- A smoke test cannot prove that individual buttons, farms, or game-specific functions work. A human or bespoke behavioral test must verify those actions.
- API providers sometimes omit usage; the **local** guard cannot enforce an exact spending cap during concurrent runs. Set a hard limit on the OpenRouter API key. The `/costs` amount is *reported known cost*, not guaranteed total billing.
- MCP bridge and JoinKeeper APK are external to this ZIP. The public `/api/panel` endpoint may lack authentication and the Cloudflare quick-tunnel URL is ephemeral. Secure those components before exposing them as a production service. Do not put the bridge token into a public URL.
- `discord.py` UI tests require dependencies installed; they were not executable in this isolated build environment.
- This release has not been run against your live VPS, Roblox client, or OpenRouter account. Deploy validation is mandatory.

## Recommended VPS `.env` values

Keep the existing `DISCORD_TOKEN`, `MCP_AUTH_TOKEN`, `MCP_URL`, `OPENROUTER_API_KEY`, and `CONNECT_HOST`. Set the following without putting secrets in chat:

```dotenv
FREEBUFF_CLI=0
OPENROUTER_MODEL=qwen/qwen3-coder-next
OPENROUTER_FALLBACK_MODELS=nvidia/nemotron-3-ultra-550b-a55b:free
MONTHLY_API_BUDGET_USD=8.00
MAX_API_REQUESTS_PER_RUN=16
BRIDGE_BREAKER_THRESHOLD=2
BRIDGE_BREAKER_COOLDOWN=120
```

If you've already spent from your OpenRouter $10 balance, set a smaller threshold. For the **hard** key cap, use OpenRouter Keys -> Edit key -> set a USD limit and monthly reset, ideally a value below your actual remaining credits. API-key enforcement happens upstream of your Python bot and is the reliable protection. See https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key and https://openrouter.ai/docs/api/api-reference/api-keys/update-keys .

## Safe installation (Ubuntu/Oracle VPS)

1. Download and copy the ZIP to your VPS (do **not** include `.env` or tokens in support messages). Extract into a new staging folder; the ZIP contains a `scriptbot/` directory.
2. Confirm **all Discord generation/revision jobs have stopped**. Running generations will be interrupted by service replacement. Keep your old installation and existing `data/` folder.
3. Install from the *staging* `scriptbot/` directory:

   ```bash
   cd ~/scriptbot_staging/scriptbot
   bash deploy/deploy_release.sh
   CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply
   ```

   `SCRIPTBOT_HOME=/path/to/scriptbot` overrides the default `/home/ubuntu/scriptbot`. It requires `rsync` and `sudo systemctl`. The script backs up existing source and `.env`, preserves the installed `.venv`, private `.env` and `data/`, and updates Python dependencies. It **does not** restart the Node bridge or the APK.

4. If the installed `.env` does not have the new controls, add them manually, retaining the existing token/key values. Restart the Python bot only while idle:

   ```bash
   cd /home/ubuntu/scriptbot
   .venv/bin/python deploy/production_check.py --bridge
   bash deploy/selftest.sh
   sudo journalctl -u scriptbot.service -n 100 --no-pager
   .venv/bin/python deploy/cost_report.py
   ```

5. End-to-end acceptance criteria before calling your installation ready:

   - Discord bot online and `/menu`, `/costs`, Stop, Fix and Re-verify visible;
   - bridge and executor connected to the **correct** `placeId`, with stable tunnel/phone access;
   - one small paid model request returns code; `/costs` shows the provider usage or an unknown-cost flag;
   - malformed code is preserved under `data/failed_candidates` and fails verification;
   - a script without a callable Snowy unload hook is **rejected**, even if a GUI appears;
   - a correct script shows new GUI, callable hook, clean console, and a `.lua` attachment in its game channel;
   - manually press representative script controls and confirm they behave correctly;
   - a simulated bridge outage prevents new paid generations; a restored bridge allows them after cooldown;
   - a provider 429 falls back or stops cleanly, never spins; Stop cancels active generation;
   - disk space, service auto-restart and HTTPS connector access remain healthy for 24 hours.

## Rollback

If deployment or live smoke tests fail, stop the service *while idle*, restore source from the backup printed by `deploy_release.sh`, leaving `data/` and `.venv/` untouched, and restart:

```bash
sudo systemctl stop scriptbot.service
rsync -a --exclude='data/' --exclude='.venv/' /home/ubuntu/scriptbot_source_backup_YYYYMMDDTHHMMSSZ/ /home/ubuntu/scriptbot/
sudo systemctl start scriptbot.service
sudo journalctl -u scriptbot.service -n 60 --no-pager
```

Use the **exact backup folder** reported by the installer; do not paste the placeholder path literally. If the service fails to start, use `journalctl` and restore before attempting further generations. Never replace `data/` or secrets with files from the ZIP.
