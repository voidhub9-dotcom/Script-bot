# ScriptBot Queue Activation Investigation — November 10, 2026

## Observed failure
The selected Pad was reached, but `activation-unconfirmed`, CanTouch=False, no PlayerGui dialog, and no same-universe teleport were observed. Four prompts were disabled, at distances up to 42 studs; some may be unrelated to the chosen pad. This is a failure of queue activation, NOT a navigation failure.

## Changes
1. Real walking (`Humanoid:MoveTo`) is the default instead of automatically enabling client-side CFrame repositioning. The existing snap code is retained, but disabled unless `AUTO_QUEUE_ALLOW_LOCAL_SNAP=1` is explicitly set in an authorized test environment. An unconfirmed movement-mode acknowledgment stops the attempt rather than using a stale setting.
2. A new read-only survey distinguishes noninteractive Workspace world-space GUIs from world-adorned, potentially interactive SurfaceGui controls parented to PlayerGui. It inventories bounded button labels, enabled prompts within 18 studs, and disabled prompts farther away.
3. Explanations no longer assume all disabled prompts belong to the selected pad, or that CanTouch=False excludes a server-side zone check.
4. It never calls unknown remotes, clicks guessed buttons, or labels an unverified queue attempt as success. Same-universe PlaceId transition is still required for success.

## Why a visible PLAY sign is insufficient
Roblox documents that CanTouch=False disables Touched/TouchEnded events on that part, but not unrelated server-side distance checks. CFrame-only overlaps do not generate ordinary physics touch events. SurfaceGui buttons in Workspace may display without accepting input; interactive SurfaceGuis ordinarily belong under PlayerGui. References: https://create.roblox.com/docs/workspace/collisions and https://create.roblox.com/docs/reference/engine/classes/SurfaceGui.

## Verification and deployment
The update has offline Python test coverage. It has not been tested against your live UGPhone or the server logic for Sweep the Moon. Test in a staging directory, after backing up the VPS installation. Use the bundled hash-checked `apply_queue_patch.py` against the previous VPS Readiness Hardening release. It refuses to overwrite files changed since that release; do not force it over newer VPS modifications.

- Download full package for a clean staging environment, retaining your existing `.env`, `data/`, Node bridge, and Android APK.
- To apply only changes: unpack the patch outside the ScriptBot project. Run `python3 apply_queue_patch.py --target /path/to/scriptbot` to check hashes, then `python3 apply_queue_patch.py --target /path/to/scriptbot --apply`. Use `--rollback /path/to/scriptbot/.queue_patch_backups/<id>` to revert if needed.
- After restart, retry one known public queue attempt and compare diagnostics. If it still fails, provide a clear screenshot or video of how a player manually starts a Moon, plus new `World-space queue survey` text. This will distinguish a real interactive surface from labels or a separate launch action.

## Limitations
This is a diagnostic and movement-correctness patch. It does not claim to solve game-specific queue activation when the actual control or server requirements are unknown. A visible label alone is not proof of a queue trigger. Do not enable forced client repositioning to bypass server gating.
