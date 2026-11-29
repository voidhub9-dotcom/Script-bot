# ScriptBot — VPS Readiness, Process Isolation & Safe Live Probe

**Release:** 2026-11-10 (incremental on `scriptbot_self_healing_verification_20261110.zip`)  
**Status:** offline-tested code; **not deployed or validated against your actual Oracle VPS, Cloudflare bridge, UGPhone, or Roblox server**.

## Changes

1. **Linux single-instance guard.** `instance_guard.py` holds a nonblocking `flock` on `DATA_DIR/.scriptbot-instance.lock` for the entire `bot.run(...)` lifetime. Another Python bot process sharing that data directory is rejected before initializing Discord. The lock is released automatically on process exit/SIGKILL; do not delete the lock file while ScriptBot is running. Different `DATA_DIR` paths are *not* mutually exclusive: configure one canonical `DATA_DIR` in your systemd service.
2. **MCP transport safety at startup.** `bot.py` refuses remote plain HTTP, credentials embedded in the URL, and remote HTTPS with no configured bridge token. Loopback HTTP is allowed for a local bridge (`127.0.0.1`, `localhost`, `::1`). Keep the public Cloudflare connection HTTPS and private; do not put the bearer token into the URL.
3. **Read-only VPS readiness check.** `production_readiness.py --live` opens an MCP session, requests its tool list, and uses `get-data-by-code` to read **only** `game.PlaceId`, `game.GameId` and `game.JobId`. It does not invoke the `execute` tool, change the selected MCP client, teleport, restart the APK, call a gameplay remote, or reset an interrupted operation. Wrong universe fails. A sibling gameplay place is accepted only when an explicit matching universe is supplied. The returned `JobId` is masked to a short SHA-256 tag; tokens, full JobId and raw bridge responses are never printed.
4. **Discord `/sessionhealth live:true`.** Managers/owner can request the same live read-only check, with the saved state and explicit limitations. The default `/sessionhealth` remains a fast local-only report.
5. **Critical supervisor correctness.** Repeated missed presence heartbeats no longer transform an **interrupted** state into **degraded**, which would have opened a path past the execution block. Starting execution while the supervisor is **recovering** is now forbidden. Cancellation during **retry backoff**, not just during a probe, ends in a persisted `interrupted` state that requires operator review.

## Limitations and threat model

- A successful probe means **client-reported identity is reachable**. It is *not* Roblox server-signed identity or proof that any gameplay feature worked.
- The Python source ZIP still does **not** contain JoinKeeper/UGPhone Android source, the running Node MCP bridge, its production service configuration, or Cloudflare account credentials. Therefore it cannot recover a closed Android app or certify a live end-to-end workflow.
- The lock protects Linux processes sharing the same `DATA_DIR` and filesystem. It is **not** a cross-host distributed lease; use a database-backed lease when deploying across multiple machines.
- The read-only inspection tool runs a pure game-property expression in the connected client. The bridge implementation must be trusted to enforce tool separation, authentication, and correct client selection.
- Local model spending controls remain a soft ceiling; configure a firm limit at your AI provider.
- Third-party game automation is subject to platform rules. Test only clients/experiences where you are authorized to do so.

## Stage and deploy (Oracle Linux)

**Do not blindly overwrite the running source.** The patch's `REVIEW_PATCH_MANIFEST.json` includes SHA-256 hashes of the prior self-healing release and refuses drifted files. If your VPS changed since that release, merge explicitly and repeat tests before deployment.

```bash
# After uploading/extracting the *patch* ZIP to a new, separate staging directory
cd /home/ubuntu/scriptbot-readiness-stage
python3 release_ops.py plan --target /home/ubuntu/scriptbot

# Confirm paths, inspect the manifest and diff, and back up the complete service first.
# Run offline tests on staged full source, or on a separate staging copy of the live tree.
sudo systemctl stop scriptbot
python3 release_ops.py apply \
  --target /home/ubuntu/scriptbot \
  --backup "/home/ubuntu/scriptbot-backup-$(date +%Y%m%d-%H%M%S)" \
  --confirm-service-stopped
sudo systemctl start scriptbot
sudo systemctl --no-pager status scriptbot

cd /home/ubuntu/scriptbot
python3 production_readiness.py --live
python3 production_readiness.py --live --json --target-place YOUR_PLACE_ID --target-universe YOUR_UNIVERSE_ID
```

Replace placeholders and paths with your real installation. The `apply` command prints the backup path. Keep this path to roll back:

```bash
sudo systemctl stop scriptbot
cd /home/ubuntu/scriptbot-readiness-stage
python3 release_ops.py rollback \
  --target /home/ubuntu/scriptbot \
  --backup /home/ubuntu/scriptbot-backup-YYYYMMDD-HHMMSS \
  --confirm-service-stopped
sudo systemctl start scriptbot
```

## Live acceptance procedure (manual, not claimed complete)

1. Before checking in with Roblox, run `python3 bot.py --check`. Make sure a second bot launched with the **same** `DATA_DIR` fails, while the main service stays running.
2. Join an authorized Roblox test environment. Run `python3 production_readiness.py --live`, and compare its current place and universe to your target. A `READY_FOR_CONTROLLED_SMOKE_TEST` verdict is permission to **begin testing**, not a certification.
3. From Discord run `/sessionhealth live:true`. Confirm the same game and no interrupted operation.
4. Test a known-good startup script with a harmless UI in a controlled client. Verify that the exact script SHA-256 and JobId stay unchanged during startup; gameplay feature behavior remains **unverified** unless separately demonstrated with trustworthy evidence.
5. Disconnect/reconnect the bridge while **idle**. Only read-only connectivity retries are automatic; gameplay actions must not be replayed.
6. Simulate a session change while a test is in flight. The operation must end `interrupted` and refuse automatic retry. Observe it for at least three missed heartbeats to confirm it remains blocked. Manually investigate, then reset if appropriate.
7. Stop the Python service while a verification is in progress, restart it, and confirm the interrupted operation is quarantined rather than repeated.
8. Finally, test UGPhone app close/reopen and queue-to-gameplay flow using the **actual external APK/bridge stack**. Neither is simulated by this patch.

**Pass criterion:** No unexpected second process, no unauthenticated transport, no execution after an unknown outcome, no false “behavior verified” status, correct game identity, and a successful measured rollback.

## Offline tests

```bash
python3 -m compileall -q bot.py discord_app.py instance_guard.py production_readiness.py session_supervisor.py
python3 -m pytest -q tests/test_instance_entrypoint.py tests/test_production_readiness.py tests/test_session_supervisor.py
```

The current environment lacks `discord.py` and `lupa` (so tests needing those modules have not run). Networked tests against your own bridge/UGPhone remain outstanding.
