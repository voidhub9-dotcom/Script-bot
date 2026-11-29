# ScriptBot / JoinKeeper: automatic game switching (release candidate)

## Why the old setup stayed in the first game

* The original Discord UI republished the selected place only from the main **Generate** workflow. Existing game-channel Fix/Update/Rewrite/Re-verify and `/script` paths did not reliably change the public panel target.
* JoinKeeper's compiled APK sent a deep-link Intent but did not clear Roblox's existing Android task, which can leave the old activity in place.
* The old hop fallback attempted cross-experience teleports that Roblox games can reject. Closing the client was disabled by default, and there was no confirmed Android/bridge handoff.
* There was no real-live-executor acknowledgement to prevent repeated attempts when already connected.

## Behavior in this release

1. `Set game`, main-menu `Generate`, Fix, Update, Rewrite, Re-verify, `/script`, and the new `/switchgame` command all publish the desired place.
2. Selection uses `selected-game.json` with an idempotent `requestId` (A -> A keeps the ID, A -> B -> A creates a new one). Changes are atomic.
3. JoinKeeper polls public `/api/panel` for the place. Patched APK launches Roblox with `NEW_TASK | CLEAR_TASK` to try to replace an already-running activity; failed launches are retried after approximately 90 seconds.
4. A **separate 15-second presence heartbeat** checks the actual executor via MCP. The panel responds `ok:false, reason:"already-connected"` after confirmed connection, suppressing more Android launches. Status expires after 90 seconds if the bridge stops confirming the game.
5. The bot waits for the executor to actually appear in the selected place **before an OpenRouter request**. A timed-out/superseded switch fails clearly instead of paying for a doomed generation.
6. If the operator changes target during an old game's generation, the old generation task is cancelled when the new request begins. Existing generated files are not deleted.
7. Optional fallback for authorized ADB cloud phones: if the switch hasn't succeeded after 90 seconds, the bot can execute one `am force-stop` + deep-link for the target. Enable only with a known-good connected device.

**Limitations:** The APK patch is a best-effort binary modification of the supplied debug APK. It has been checked offline (DEX checksum, ZIP, Android v2 signature structure) but has **not been installed or tested on UGPhone**. Android background-launch restrictions, Roblox client behavior and a nonstandard executor can still prevent joining. ADB fallback is only possible if your cloud phone exposes authorized ADB to the VPS. Do not claim the phone switched before MCP confirms the place.

## Deploy the Python bot (when idle)

Copy `scriptbot_game_switch_20261108.zip` to your VPS and unpack to `~/scriptbot_staging` so it contains `~/scriptbot_staging/scriptbot/`.

```bash
cd ~/scriptbot_staging/scriptbot
bash deploy/deploy_release.sh
CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply
```

The installer backs up the old source and preserves `.env`, `.venv`, and `data/`. Do not run it during a generation.

## Deploy the changed bridge panel route (also required)

```bash
cd /home/ubuntu/scriptbot
bash deploy/install_switch_bridge.sh
CONFIRM_IDLE=YES bash deploy/install_switch_bridge.sh --apply
```

This expects `/home/ubuntu/mcp-mobile/src/http/routes/api/panel.ts` and runs the bridge's `npm run build`. If your bridge uses another layout, **do not force this script**; adapt the route manually after a backup.

Verify without exposing your tokens:

```bash
cd /home/ubuntu/scriptbot
.venv/bin/python deploy/check_game_switch.py
```

## On UGPhone

The provided experimental `JoinKeeper-GameSwitch.apk` uses a **new signing certificate**. Android will usually refuse to install it over the previous JoinKeeper package. **Record the bridge URL and device token privately**, uninstall the old test build, install the new one, then enter your URL and token again. The private token is not included in this release. Do not forward it to anyone.

Keep JoinKeeper monitoring active and grant any system permissions the existing app requests. The APK uses the same deep-link protocols and device settings as your uploaded debug APK.

## Two-game acceptance test

1. Keep the executor running in game A and use `/switchgame <placeId-of-B>` in Discord.
2. Within JoinKeeper's poll/retry interval the phone should launch game B. The bot must **wait**, not generate code or deduct OpenRouter credits, until the MCP executor reports the place ID of B.
3. Check `deploy/check_game_switch.py`: the selected place and actual presence must match, and the live panel should say `reason:"already-connected"`.
4. Use `/switchgame <placeId-of-A>` and confirm it returns to A. It must not restart Roblox repeatedly while already connected.
5. Disconnect the bridge: status must not incorrectly indicate that the target is connected. Reconnect and confirm recovery.
6. Run normal `/menu` → Generate in a *different* game channel. Confirm script delivery remains unchanged.

## Optional authorized ADB fallback

On the VPS, when ADB and a reachable UGPhone device are available:

```dotenv
UGPHONE_ADB_SERIAL=HOST_OR_ADB_DEVICE_SERIAL
UGPHONE_ROBLOX_PACKAGE=com.roblox.client
GAME_SWITCH_TIMEOUT=180
```

`adb devices` must show the chosen device as authorized. The bot attempts **one** force-stop and start Intent 90 seconds into a failed switch, and still waits for a real MCP join. Without this environment variable, ADB is completely disabled.

To avoid conflicting with JoinKeeper, leave `HOP_ROBLOX_TELEPORT=0` (default). Cross-experience teleports are not a reliable replacement for a device launch.

## Rollback

* Restore Python source from the dated `scriptbot_source_backup_*` folder created by `deploy/deploy_release.sh`, keeping `.env`, `.venv`, and `data/`.
* Restore the bridge route from its `panel.ts.backup-*` file, rebuild `mcp-mobile`, and restart `mcp-bridge.service` while idle.
* Reinstall the earlier JoinKeeper build (the different signing certificate may again require uninstall), then restore the saved URL/token.

## Tests

`python -m unittest discover -s tests -p 'test_game_switch.py' -q` verifies A/B/A, idempotent selection, presence acknowledgements, superseded jobs, and timeout without charging AI. `node deploy/test_switch_panel.cjs` simulates panel responses with new and stale selection IDs. Run full `bash deploy/selftest.sh` on a VPS with dependencies installed.
