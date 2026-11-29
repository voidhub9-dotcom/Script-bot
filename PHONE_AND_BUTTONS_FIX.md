# ScriptBot: game-menu feedback and phone diagnostics

This update addresses the misleading Discord "Working — fix in progress" card
when the executor is connected to a **different** Roblox game, plus cases when
the channel has no saved Lua to fix or re-verify. It does not bypass verification.

Changes:

* Game-channel `Fix`, `Update`, `Rewrite`, and `Re-verify` announce that they
  are checking UGPhone **before** sending paid AI requests.
* If no Lua has ever been delivered, `Fix`/`Update` and `Re-verify` return a
  clear private error instead of creating a never-completing Working card.
* A disconnected/wrong-game executor results in an explicit wait status and,
  if the switch times out, a private failure reply as well as an edited card.
* Game menu now includes **Phone status** beside Stop. `/phone` works even
  with old menu messages; `/phone` is read-only and spends no API credits.
* `Info` includes the cached phone connection status. It checks the request
  ID, place ID, last observed places, and heartbeat freshness.
* The persistent game menu logs interaction exceptions and provides a private
  error instead of silently discarding them.
* Existing code generation, Snowy verification, storage and model selection
  are unchanged.

## Deploy on VPS

Stage the ZIP in a separate directory. Do not overwrite your production
`.env`, `.venv`, or `data/`. After confirming that there is no active job:

```bash
cd ~/scriptbot_staging/scriptbot
bash deploy/deploy_release.sh
CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply
sudo systemctl restart scriptbot.service
cd /home/ubuntu/scriptbot
.venv/bin/python deploy/check_game_switch.py
```

The installer creates a source backup for rollback. Check `journalctl -u
scriptbot.service -n 80 --no-pager` for menu callback errors. Run `/phone`
from Discord to compare requested place vs actual executor; do not assume a
successful game switch from an Intent alone.

## Accessibility APK limitation

Both supplied JoinKeeper APKs are compiled builds that do not contain or
register a Java/Kotlin AccessibilityService. On UGPhone it is correct for them
not to appear in Settings > Accessibility. To add that Android component,
you need JoinKeeper's original Android Studio project, or a separately built
companion app with the proper manifest. The included
`JoinKeeperAccessibilityCompanion` source is a **preview companion project**;
it cannot be installed until compiled and signed, and has not been tested on
UGPhone. It may fail on OEM-specific Settings or Roblox lifecycle behavior.

Never enable Android Accessibility services from untrusted developers, and do
not enter private MCP or Discord tokens in companion app settings.
