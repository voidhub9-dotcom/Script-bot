# ScriptBot + OpenRouter (free initial test)

## Set up

1. Create an API key at https://openrouter.ai/settings/keys. Set a key credit limit if using paid models. **Never paste the key into Discord or commit it to Git.**
2. In `/home/ubuntu/scriptbot/.env`, preserve existing `DISCORD_TOKEN`, `MCP_AUTH_TOKEN`, `MCP_URL`, and `CONNECT_HOST`, then add/update:

   ```dotenv
   FREEBUFF_CLI=0
   FREEBUFF_API_KEY=
   OPENROUTER_API_KEY=YOUR_KEY_HERE
   OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
   ```

   Clear `PERPLEXITY_API_KEY`, `GEMINI_API_KEY`, `FALLBACK_API_KEY` if you don't want other providers used. `FREEBUFF_CLI=0` means the FreeBuff CLI won't be started. Leave the bot and bridge tokens intact.
3. Install requirements if necessary: `.venv/bin/pip install -r requirements.txt`
4. Before restarting, run `.venv/bin/python deploy/check_openrouter.py`. It checks authentication and that the model is listed without generating or charging tokens. For complete local tests run `.venv/bin/python -m unittest tests.test_openrouter -v` or `bash deploy/selftest.sh`.
5. **Only when no generation is active**, back up the existing deployment and replace the bot's Python source with the updated ZIP. Then `sudo systemctl restart scriptbot.service` and `sudo journalctl -u scriptbot.service -n 60 --no-pager`.
6. Test a small `/generate` request first. A key-check success does not prove live script generation, executor connection, or verification.

**Important:** Archive files must be copied to the VPS; editing your local ZIP does not deploy them. The Node bridge and Android APK are not replaced by this package. Avoid overwriting your `.env` or existing `data/` directory. The archive may contain example deployment scripts; do not run them against a production server without review.

## Model options

Default: `nvidia/nemotron-3-ultra-550b-a55b:free` (free, subject to quota and availability). You can later use an exact OpenRouter model ID in `OPENROUTER_MODEL`. `openrouter/free` routes automatically to an available free model, but a pinned model gives more reproducible quality. Check https://openrouter.ai/collections/free-models for current IDs and availability. Discord's old FreeBuff style model keywords (e.g. `Opus`) are ignored for OpenRouter; exact `vendor/model` IDs override the configured model per request.

OpenRouter's free models currently have 50 requests/day and 20 requests/minute caps, with a higher daily quota after purchasing credits. One script may consume multiple requests due to repairs and continuations. Free-tier endpoints may have additional privacy and data-use restrictions—don't send secrets or personal data.
