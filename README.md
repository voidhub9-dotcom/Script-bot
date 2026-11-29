## VPS readiness hardening (2026-11-10)

See [VPS_READINESS_HARDENING_20261110.md](VPS_READINESS_HARDENING_20261110.md).
On Linux, the bot holds a single-instance lock for its entire process lifetime;
remote MCP transport must use HTTPS with a bridge token, or a local loopback URL.
`python3 production_readiness.py --live` tests the MCP handshake and client-reported
PlaceId/universe/JobId without executing gameplay actions. Managers may also run
`/sessionhealth live:true`. An interrupted session cannot become runnable because
of missed heartbeats or cancelled recovery backoff. **The APK/bridge were not modified
or live-tested in this release.**

## Session supervisor and gameplay verification gate (2026-11-10)

See [SELF_HEALING_VERIFICATION_RELEASE_20261110.md](SELF_HEALING_VERIFICATION_RELEASE_20261110.md).
`/sessionhealth` reports the current recovery state; `/sessionreset ACKNOWLEDGE_UNKNOWN_OUTCOME`
requires server-manager/bot-owner permissions and clears the safety block only after
an operator has inspected a potentially half-executed session. Three missing presence
heartbeats degrade status; a read-only bridge recovery attempts to reacquire the
correct executor without replaying any execute/teleport action. An exact Lua SHA,
PlaceId, universe and JobId bind each startup check. Changing servers during the
check invalidates it. `/featurediagnose` distinguishes startup verification from
human-reported or read-only feature observations; it does not assert actual gameplay
behavior. The existing queue and Android/bridge implementations are unchanged.

## Gameplay diagnostics update (2026-11-10)

See [GAMEPLAY_DIAGNOSTICS_20261110.md](GAMEPLAY_DIAGNOSTICS_20261110.md).
After generating a saved game script, use `/featurediagnose <number>` to
combine source findings, exact-version human reports, and repeated read-only
OFF/ON measurements. Fix can now use measured discrepancies as cautious repair
hypotheses. A running UI, observed remote, or metric delta is **not** a verified
gameplay result; test important features yourself and record outcomes using
`/featuretest`. No changes to Android, bridge or queue navigation behavior.

# Latest review: 2026-11-09

Start with [REVIEW_REPORT.md](REVIEW_REPORT.md) and [ROLLOUT_AND_ROLLBACK.md](ROLLOUT_AND_ROLLBACK.md). This is an offline-tested release candidate; no live deployment or UGPhone verification was performed. New remote actions require exact current evidence. Historical release notes and Lua filenames are not new verification claims.

# Scriptbot

A Discord bot that generates Luau scripts for a selected Roblox place, gathers context from an MCP bridge, and optionally checks the generated script in a connected client.

## Setup

1. Use Python 3.11 or newer and install dependencies with `python -m pip install -r requirements.txt`.
2. Copy `.env.example` to `.env`. Set `DISCORD_TOKEN`, `MCP_URL`, and one LLM provider. For the CLI provider, install and authenticate `freebuff`, then set `FREEBUFF_BIN` to its executable path. Set `FREEBUFF_CLI=0` when using only an API provider.
3. Set `MCP_AUTH_TOKEN` on both sides of the bridge if the bridge requires authentication. Keep `.env` private.
4. Run `python bot.py --check`, then `python bot.py`.

Configure more than one provider to let the bot try the next one if an earlier provider fails. Supported keys are `OPENROUTER_API_KEY`, `FREEBUFF_API_KEY`, `PERPLEXITY_API_KEY`, `GEMINI_API_KEY`, and the optional `FALLBACK_API_KEY` with `FALLBACK_URL` and `FALLBACK_MODEL`.

Use `/menu` to generate into a game channel, or `/test` for a one-off result. `/connect` returns the bridge connector privately when invoked as a slash command. If a token is configured, the prefix command does not display the connector in a channel.

Invite the bot with application-command access and permissions to send messages and attach files. `/menu` also needs Manage Channels. Prefix commands additionally need the privileged Message Content intent enabled for the application in the Discord developer portal; slash commands are the simpler default. Generated files are posted as `.lua` attachments with their saved version number. A failed generation does not create an empty game channel. First-client auto-build retries failed builds after 15 and 60 minutes, up to three auto-build attempts total, then requires operator action; it does not loop indefinitely.

## Verification

Live verification requires a bridge with `list-clients`, `set-active-client`, `get-data-by-code`, and an execute tool. The bot checks that the selected client's `game.PlaceId` exactly matches the requested place before it runs generated code. It clears the prior Snowy unload hook, takes a clean console/UI baseline, executes the script, then checks new console errors, a later place probe, a new ScreenGui, and a callable Snowy unload hook. A generic `loaded` console message by itself is not enough to pass. These are smoke checks; they do not prove the script's behavior is correct. `/test verify:false` delivers an **Unverified** result.

One request triggers automatic context gathering, generation, structural checks, and up to five generation attempts by default with live error feedback (configurable via `GENERATE_ATTEMPTS`, capped at eight). Revisions default to three attempts (`REVISE_ATTEMPTS`, capped at six). The generated script is asked to rebind evidenced paths when the character or game state changes, avoiding edits for routine respawns or moved instances. Game-specific server mechanics that are absent from client evidence cannot be guaranteed or safely inferred; the bot reports those limits instead of inventing working controls. A matching client must be connected for live verification, and the bot stops before calling a model when it is not.

Generated code runs in the connected executor. Review the script and use a client you control. Keep the bridge token and the `/connect` response private.

## Tests

Run `python -m unittest discover -s tests -p 'test_core.py' -v` for fast safety checks. The existing integration scripts can be run with `python tests/test_mcp.py`, `python tests/test_llm.py`, `python tests/test_llm_cli.py`, and `python tests/test_verify.py`; the last takes about a minute. `python tests/test_ui.py` needs `discord.py` installed.

The system prompt lives in `llm.py`. Request framing and verification feedback live in `pipeline.py`. Run `python -m unittest discover -s tests -p 'test_prompts.py' -v` after editing either. These checks cover output extraction and retry behavior; a real game and model are still needed to assess generated feature quality.

The `deploy/` directory includes exploratory probes and deployment helpers. Review and adapt service paths and host settings before using them in another environment.

## Reliability hardening (2026-11-07)

- Parse Lua independently of FreeBuff's `@@BEGIN@@` / `@@END@@` transport envelope; incomplete output is continued and line-overlap is deduplicated. Do not execute terminal UI chrome as Lua.
- Retry provider failures without discarding the request. When more than one model provider is configured, a structurally invalid model reply can fall through to another provider.
- Require Snowy UI library, window, settings tab and unload-hook structure before live execution; reject empty UI callbacks and comment-only fake implementations. These static checks are **not** a complete Luau syntax or feature verifier.
- Fail closed if console/probe readiness cannot be inspected, and do not accept generic `loaded` messages instead of a new GUI. A successful result is a **startup smoke test**, not proof that every control works.
- Preserve per-game run locks throughout a long job (no mid-generation TTL expiry). Discord Stop now signals FreeBuff's worker to cancel and terminates its tmux server.
- Save output scripts and session state atomically. Never overwrite `.env` or the `data/` folder during an upgrade.

Run `bash deploy/selftest.sh` before deployment. See `PRODUCTION_RELEASE.md` for current staged deployment, budget controls, read-only preflight, acceptance checks and rollback. `HARDENING_NOTES.md` documents the earlier reliability work. The APK and VPS bridge implementation are separate and were not modified.
