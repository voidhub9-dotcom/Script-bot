# ScriptBot — Pad Footprint / Queue Arrival Fix (2026-11-11)

Baseline: `scriptbot_client_lifecycle_recovery_20261111.zip`.

## Root cause
The navigator previously counted a pad as reached using only horizontal distance to the center, while the activation survey used another loose world-axis check. For rotated or small pads, `reached=1` and `standing over pad=False` could both be reported, although the character was never consistently inside the pad footprint.

## Changes
- Use pad-local `CFrame:PointToObjectSpace` geometry for both navigation and survey.
- Check X/Z footprint plus standing-height above the pad's top face, including rotated pads.
- Require 0.9 seconds of confirmed residence before recording an arrival.
- If a character briefly drifts outside while waiting, use up to two ordinary `Humanoid:MoveTo` recenter attempts; stop if ejected or far outside. Never treat arrival as teleport confirmation.
- Report `G:x:z:h:halfX:halfZ` in tenths of a stud, in the pad's local coordinate frame. The survey decoder remains backward compatible.
- No fabricated remotes, direct gameplay server calls, or modified queue trigger mechanisms.

## Limits
This fixes contradictory arrival detection and improves pad positioning. It **does not prove** a game with `CanTouch=False` has a working positional queue trigger. If the pad lacks enabled input or valid server-side matchmaking, `activation-unconfirmed` remains an expected safe outcome. Live UGPhone validation has not been performed.

## Installation
Extract the patch ZIP outside the running project. Stop ScriptBot; back up its entire working directory including configuration and data. Run:

```
python3 /path/to/patch/apply_patch.py --target /path/to/ScriptBot
python3 /path/to/patch/apply_patch.py --target /path/to/ScriptBot --apply
```

The installer checks the exact baseline hashes and refuses a modified file. It creates a timestamped backup of `auto_queue.py` before changing it. Preserve `.env`, `.venv`, and `data/`.

After installation:

```
.venv/bin/python bot.py --check
.venv/bin/python production_readiness.py --live
```

Restart ScriptBot and run one controlled lobby-to-game test. Observe the new pad-local geometry values, `standing over pad`, and whether the game actually teleports. Do not infer success from proximity alone.

## Local validation
Automated tests cover rotated coordinates, stable arrival, limited recentering, survey compatibility, and prior queue/game-switch/readiness checks. No real Roblox execution tested.
