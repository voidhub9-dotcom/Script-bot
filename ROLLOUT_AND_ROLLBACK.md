# Staged rollout and rollback

No live deployment was performed during this review. Keep the existing phone app, bridge and Cloudflare setup. Do not run historical probe/patch scripts as an installation sequence.

## 1. Prepare a separate staging directory

Unpack this ZIP somewhere **other than** the running installation. Preserve the existing `.env`, `.venv`, `data/`, secrets, Android installation and Node bridge. Determine the actual service account and working directory with `systemctl cat scriptbot.service`; do not assume the example `/home/ubuntu` matches Oracle Linux.

Create an isolated review environment, preferably using Python 3.12:

```bash
cd /absolute/path/to/staged/scriptbot
python3 -m venv /tmp/scriptbot-review-venv
/tmp/scriptbot-review-venv/bin/python -m pip install -r requirements-tested.txt
/tmp/scriptbot-review-venv/bin/python -m pytest -q tests --timeout=30 -ra
```

The two missing-v9-fixture skips are documented in REVIEW_REPORT.md. Any additional skips, timeout or failure requires investigation. Lupa executes the inventory and shell against simulations; it does not emulate all Roblox APIs or replace native Luau/live testing.

To run the panel route test with its tested TypeScript version:

```bash
npm install --prefix /tmp/scriptbot-review-node --no-audit --no-fund typescript@5.9.3
NODE_PATH=/tmp/scriptbot-review-node/node_modules node deploy/test_switch_panel.cjs
```

## 2. Compare with the actual VPS source

```bash
python3 release_ops.py plan --target /actual/scriptbot/path
```

The manifest records original and patched hashes for each changed source file. The plan refuses conflicting/newer production files, symlinks, protected paths and modified staged bytes. If it refuses, merge the actual newer VPS changes into a separate staged release and rerun its checks. **Do not bypass the conflict check or overwrite the live tree with this ZIP.**

Review `REVIEW_DIFF.patch`. Newly generated game-specific remote actions now require stricter evidence and may be omitted/rejected. Schema-1 game snapshots require a fresh scan. The deterministic module shell is opt-in, and the complete Node bridge and Android APK are not replaced.

## 3. Install only while idle

Wait for active runs to finish or Stop them and confirm cleanup has completed. `CONFIRM_IDLE` is the operator's assertion: the installer cannot independently prove Discord/phone inactivity.

```bash
SCRIPTBOT_HOME=/actual/scriptbot/path \
REVIEW_PYTHON=/tmp/scriptbot-review-venv/bin/python \
CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply
```

The installer checks source conflicts and the Python suite before stopping the service, then applies only manifest-listed source changes. It creates a source-only rollback directory outside production and prints its path. It does not install packages into the production virtual environment, copy configuration/data, restart the bridge, or touch Android. New source uses the existing stdlib/aiohttp/discord runtime dependencies and requires Python 3.11+.

If a check after stopping fails, the service stays stopped. Use the staged copy of `release_ops.py` to roll back. Retain staging until acceptance and rollback are complete.

## 4. Validate before unattended operation

- Check `systemctl status scriptbot.service` and recent logs. A running process alone is not gameplay verification.
- Test known-working Discord commands and `.lua` delivery.
- Perform the switching, Stop, disconnect/rejoin, scan, spending and per-feature checks in REVIEW_REPORT.md. Verify reported place/job and hashes.
- Test harmless read-only/local features first. Do not automatically invoke purchases, selling, trading or other irreversible actions.
- Confirm unknown/unobserved features remain labeled untested. A successful GUI, remote lookup or `pcall` does not demonstrate gameplay effect.
- Keep the deterministic module assembler opt-in until its real Snowy startup/unload behavior passes.

## 5. Roll back while idle

Substitute the exact backup path printed by installation. Run rollback from **staging**, since a newly added rollback helper may remove its installed copy when restoring the old source.

```bash
sudo systemctl stop scriptbot.service
/tmp/scriptbot-review-venv/bin/python /absolute/path/to/staged/scriptbot/release_ops.py \
  rollback --target /actual/scriptbot/path \
  --backup /actual/scriptbot/path_source_backup_TIMESTAMP \
  --confirm-service-stopped
sudo systemctl start scriptbot.service
sudo systemctl --no-pager --full status scriptbot.service
```

Rollback verifies stored and installed hashes, restores old source, and removes only source files added by this release when their installed hashes still match. It refuses to clobber later edits. It leaves `.env`, `.venv`, `data/` and unrelated files intact. New data records are additive; old schema-1 readers may ignore schema-2 intelligence and will need a fresh scan. There is no Android or bridge rollback because neither was changed.
