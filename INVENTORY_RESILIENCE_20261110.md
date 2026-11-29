# ScriptBot Inventory Scan Resilience — 2026-11-10

## Changes
- Increase bounded full-scan deadline from 30s to 110s and allow 9s per page.
- Retry a timed-out or malformed page up to twice (three attempts total), with short bounded delays.
- Extend bridge-side nonce-bound scan cache life to 150s for slower 16-page scans.
- Serialize inventories within one Pipeline so overlapping scans cannot invalidate each other's bridge-side page cache.
- Reject mixed job IDs, duplicate object paths, and missing final pages rather than treating them as success.
- Do not overwrite previously saved complete inventory when a new scan fails or is only partial.
- Never treat an old saved snapshot as current-session evidence. A failed scan still stops selection safely.

## Deploy on Oracle Linux
Use only if your deployed source matches the previously delivered Queue Activation Investigation release. Run in your project directory using the Python virtual environment.

1. Stop your ScriptBot service using its actual systemd unit name.
2. Back up your application and the `data/` directory.
3. Unzip the *patch* into a separate temporary directory.
4. Execute `python3 apply_inventory_patch.py --target /path/to/scriptbot` (dry run).
5. If baseline hashes match, execute the same command with `--apply`.
6. Run `.venv/bin/python bot.py --check` and `.venv/bin/python production_readiness.py --live`.
7. Restart your service and repeat the Discord feature picker test.

The installer never touches `.env`, `.venv` or `data/`. Use the rollback path printed by the installer if tests fail.

## Validation and limitations
Offline unit coverage includes page-15 timeout recovery, persistent failure preserving prior data, server identity change, concurrent scan serialization, and the existing queue tests. No live Oracle/UGPhone connection was used in this build. This patch does NOT fix unresponsive bridges, unsupported in-game queue activation, or guarantee discovery when live inspection itself fails. `intelligence` warnings may still appear if failures persist; they should no longer result from the old 30s total budget or destroy the last saved complete snapshot.
