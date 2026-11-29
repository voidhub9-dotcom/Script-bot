# ScriptBot — working notes for agents

ScriptBot is a Discord bridge that generates Roblox Lua scripts. The live copy
runs on an Oracle VPS; **the VPS is the source of truth**, not this folder.

## Reaching the VPS

Always go through the wrapper — it works from the local desktop shell and from
an ephemeral cloud workspace, and it finds the key on its own:

```bash
bash tools/vps.sh                                  # uptime + service state
bash tools/vps.sh 'journalctl -u scriptbot -n 60'
bash tools/vps.sh -t 'cd ~/scriptbot2 && .venv/bin/python -m pytest -q'
bash tools/vps.sh -f path/to/file.zip              # scp with sha256 check
```

Key search order: `$SB_KEY`, `tools/keys/vps_deploy_ed25519`, `.secrets/vps_deploy_ed25519`,
`~/.ssh/vps_deploy`, `~/.ssh/scriptbot_deploy`, `~/.ssh/ivory`, then the Windows
profile. `tools/keys/vps_deploy_ed25519` is a dedicated, revocable deploy key
whose public half is in the VPS `authorized_keys`; it exists so cloud sessions
work without the user's personal key. Do not copy any other private key into
this folder.

If nothing is found the script exits 2 with instructions. In a cloud chat that
means the project folder did not carry `tools/keys/` — report that rather than
asking the user to paste key material into chat.

## Never print

`~/.ssh/*` contents, `~/scriptbot2/.env` values, `data/`, OAuth tokens, Discord
tokens. Name keys, mask values.

## Live facts

- User `ubuntu@129.146.98.147`, host `ivory-vnic`, code in `/home/ubuntu/scriptbot2`
  (the old `/home/ubuntu/scriptbot` tree was deleted on 2026-11-26; do not recreate it).
- Service: `scriptbot.service`. Passwordless sudo is available:
  `sudo systemctl restart scriptbot.service`. Restarting drops nothing that a
  backup does not cover, but **never restart while a generation is in flight**.
- Backups before edits: `tar czf ~/scriptbot2_backup_$(date +%s).tgz -C ~ scriptbot2`.
- Tests: `.venv/bin/python -m pytest`, with `DATA_DIR` pointed at a scratch dir.
  `deploy/selftest.sh` uses system python and fails on missing pytest — use the venv.
- Readiness: `.venv/bin/python deploy/production_check.py` should print
  `READINESS: PASS`.

## Rules that matter

- Diff the live tree against any incoming archive before copying. Files in an
  archive are often older than live; older is not safer.
- Never edit a verification gate to make a script pass. Unverified output is
  reported as unverified.
- `AUTONOMOUS_GENERAL_FALLBACK=1` in `.env` delivers a deterministic script when
  a game exposes no remote contract. By default (`UNIVERSAL_TOOLKIT=1`) that is the
  universal toolkit: engine-level features (movement, ESP, aim assist, camera,
  utility) that use no game remotes, labelled `UNIVERSAL TOOLKIT — engine-level
  features, no game-specific automation`. `UNIVERSAL_TOOLKIT=0` restores the
  read-only hub, labelled `READ-ONLY FALLBACK — no gameplay automation`. Both make
  no model call and must keep `gameplay_request_fulfilled: false` and
  `gameplay_behavior_verified: false` until a feature is actually tested in-game.
  Do not fabricate remote arguments to make either look like real automation.
- Learn first: with a connected client the fallback runs `game_profile` (full client dump plus a conservative active
  probe) before choosing features, and bakes only evidenced targets into the script. Remote calls are replayed only
  with arguments the game itself sent during the probe. `GAME_PROFILE=0` disables learning; `PROFILE_ACTIVE_PROBE=0`
  makes it observe-only. The probe never fires paid, spending or session-ending interaction points.

## Tools in this folder

- `tools/vps.sh` — SSH wrapper (above).
- `tools/upload-token.sh` — hidden prompt (or `--from-file`) → writes
  `DISCORD_TOKEN` into `<target>/.env` over ssh stdin, mode 0600, atomically.
  Default target is `/home/ubuntu/minohub`; never goes through `~/incoming`.
- `tools/token-upload/` — the token tool as a Windows exe:
  `dist/upload-token.exe` (prompt, drag a file onto it, or `-from-file`).
  Same behaviour as `upload-token.sh`, but it does ssh itself with
  `golang.org/x/crypto/ssh` and pins the VPS ed25519 host key. Rebuild:
  `cd tools/token-upload && GOOS=windows GOARCH=amd64 go build -ldflags "-s -w" -o dist/upload-token.exe .`
- `tools/scriptbot-upload/` — Go drag-and-drop uploader; prebuilt
  `dist/scriptbot-upload.exe`. Rebuild needs Go 1.26+ (go.mod pins 1.26).
- `android/ScriptBotUpload/` — the same uploader as an APK, built without Gradle.
  Ed25519 keys do not work there (JSch needs Java 15+); it generates RSA instead.
