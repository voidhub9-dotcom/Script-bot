# ScriptBot — Adaptive Investigation Release (2026-11-09)

## Scope

This update changes `autonomous_investigation.py` and its tests, not the working Android game switcher, Node bridge, OpenRouter settings, static audit, or Lua delivery. It deepens **read-only, current-client** investigation before General Utility's explicitly labeled fallback.

## Changes

- Follow-up search terms are derived from newly discovered object names, including CamelCase remotes; maximum four searches per investigation and 30-second hard time budget (default 24 seconds).
- Search seeds can come from client-observed action-related tools and proximity prompts when the game title is only `place <id>`.
- Responses must match the selected `placeId` and exact Roblox `jobId`, and have structurally valid, bounded metadata. Malformed responses, session changes and timeouts cannot add evidence.
- The general client inventory remains capped at 64 entries. Newly discovered records are also preserved separately in `investigationDiscoveries` and summarized in the investigation report (at most 128 records) rather than silently disappearing from the diagnostics.
- Reports include search count, new objects, per-search status, budget exhaustion, and an explicit `gameplayVerified: false` field.
- Searching reads client-visible object metadata only; it neither invokes remotes nor retrieves private server code. An observed object is not an observed remote call and does not establish arguments, authorization, or successful gameplay behavior.

## How to test safely

1. Stop current generation, back up the VPS source and retain `.env`, `.venv` and `data/`.
2. Compare this release against live source; stage instead of blindly overwriting later changes.
3. Run `python -m unittest tests.test_autonomous_investigation -v` from the project root.
4. In a connected Roblox session request General Utility and inspect the investigation count and audit report. Expect read-only fallback when no valid call contract is observed.
5. Confirm A→B→A game switching, Stop, and Discord delivery before treating it as a deployment candidate.

## Local validation

- 9 targeted investigation tests passed.
- 179 available Python unit tests passed (3 modules require unavailable `discord.py` and/or `lupa`).
- Python compilation and ZIP integrity checked.
- No live VPS, UGPhone, Android, Snowy or OpenRouter test performed.

## Limits / readiness

This release makes unattended investigation more thorough and honest, but **cannot guarantee** discovering every game mechanic or generating 100%-working scripts. For many games, no call-argument evidence will be available without observed legitimate interactions; the gate must not invent it. This is a staging candidate, not production certification.
