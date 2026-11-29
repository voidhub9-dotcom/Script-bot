# ScriptBot — Universal Toolkit (no-contract fallback)

## Problem

When a game exposes no observed remote call contract, the pipeline refuses to invent game-specific
automation (correct) and delivered only four read-only inspections. In practice that meant most games
got a script with no real features, regardless of how capable the game's client is.

## What changed

A new deterministic builder, `universal_toolkit.py`, replaces the read-only hub as the no-contract
fallback. It uses **only standard Roblox client APIs**, never a game's remotes, so it needs no per-game
data. It makes zero model calls, passes the existing structural, preflight and feature-audit gates with
no blockers or warnings, and is delivered through the same Snowy UI contract (`UI Settings` tab,
`getgenv().SnowyStudiosUnload`, ready line) as every other script.

| Tab | Features |
| --- | --- |
| Movement | Walk speed, jump power (JumpPower or JumpHeight), infinite jump, custom gravity, fly (works on touch), noclip, click teleport (Ctrl+Click or tap) |
| Visuals | Player ESP (Highlight + name/health/distance, nearest 30, team colors), fullbright, field of view, camera zoom unlock |
| Combat | Aim assist: FOV circle limit, smoothing, team check, line-of-sight check, hold-RMB or always-on (touch default) |
| Automation | Auto prompts (collect/sell/open/claim), instant prompts, auto click detectors, auto touch pickups, go to nearest target; keyword filter, range and interval sliders |
| Utility | Go to player, spectate, anti-AFK, low graphics, reset, rejoin, server hop, copy rejoin script |
| Inspect | The old read-only hub's four inspections plus executor capability labels |

Every toggle starts **off**; nothing touches the game at load. Every feature restores what it changed
(speed, gravity, lighting, FOV, zoom, collisions, quality) on toggle-off and on unload, re-applies itself
after respawn and after the game resets the property, and disconnects every connection it made.

## Files

- New: `universal_toolkit.py`, `tests/test_universal_toolkit.py`, `tests/fixtures/roblox_sim.lua`,
  `tests/fixtures/toolkit_scenarios.lua`, this note.
- Changed: `config.py` (+`universal_toolkit`, env `UNIVERSAL_TOOLKIT`, default on), `pipeline.py` (fallback
  branch chooses the builder; imports), `discord_app.py` (card badge and report lines for the new mode),
  `tests/test_request_fulfillment.py` and `tests/test_hardening.py` (tests of the old raise-on-failure behavior). Learning adds: `game_profile.py`, `tests/test_game_profile.py`, `tests/fixtures/{profile_world,learned_scenarios}.lua`; `config.py` gains `game_profile` (`GAME_PROFILE`) and `profile_active_probe` (`PROFILE_ACTIVE_PROBE`), both default on.

## Delivery labelling (unchanged in spirit)

`delivery_mode` is `universal_toolkit`; `gameplay_request_fulfilled` and `gameplay_behavior_verified`
are both `false`. Discord shows `UNIVERSAL TOOLKIT — engine-level features, no game-specific automation`.
Nothing here claims game-specific automation or in-game verification. `UNIVERSAL_TOOLKIT=0` restores the
old read-only hub; `AUTONOMOUS_GENERAL_FALLBACK=0` still fails closed and wins over both.

## Learn the game first, then decide (new)

`game_profile.py` adds a three-stage pipeline that runs before any script is built:

1. **Learn.** A background scan inside the client walks the whole visible game (Workspace, ReplicatedStorage,
   your player, StarterPack) in time slices and records remotes, proximity prompts, click detectors, touch
   pickups, GUI buttons and their text, currency values and attributes, tools, enemies (humanoids that are not
   players), spawns, zone-named parts and a map overview, up to about 790 records. The bot polls status and
   pages the records back (6 per call, each record validated; one malformed record rejects the page).
   An **active probe** (default on, `PROFILE_ACTIVE_PROBE=0` for observe-only) then fires up to 15 distinct,
   safe interaction points one at a time: it teleports next to a prompt, fires it, waits 1.3 s, and records
   which values changed and which remotes the *game itself* called, with their arguments. Calls that also
   happen while idle (analytics pings) are subtracted. It never fires anything whose text mentions Robux,
   gamepass, VIP, buy, purchase, shop, rebirth, reset, upgrade, trade, teleport, leave and similar, never
   presses hidden buttons, and restores your position afterwards. The whole dump is saved to
   `data/dumps/<placeId>.json` (atomic, hashed).
2. **Analyze.** Deterministic rules classify each target into sell, claim, hatch/open, upgrade, collect or
   travel from its labels, adding confidence for observed effects. It also derives currencies (leaderstats
   first), locations, enemy types and replayable calls. Paid/Robux points are counted and ignored.
3. **Decide.** Features are chosen only from what was found, each with its reason, and baked into the script
   with exact object paths. Nothing is chosen for a game that did not show the mechanic.

**Certainty measures.** Every recorded path is round-tripped in the client with the same resolver the delivered
script uses; if it does not lead back to the same instance, or two different objects share it, **all** copies are
dropped before the probe can touch them. Each learned feature is labelled `seen working: <effect>` only when the probe
watched a target of that mechanic visibly change a value or make the game call a remote; otherwise it says
`NOT seen working, inferred from names`. When a feature is switched on and none of its learned targets exist in the
server you are in (changed game, another place), it switches itself off and tells you to learn again instead of
silently doing nothing. These reduce uncertainty; they do not remove it, and nothing here has run in a real game.

The delivered script gains a **Learned** tab (first): one toggle per learned mechanic using the exact paths
(prompts, click detectors, touch parts, GUI buttons pressed through their connections), a walk-to-target option
(off by default), learned locations with go/back, currency readout, enemy ESP and auto attack, and per-call
**replays** of remote calls the game made during the probe, with the exact observed arguments (primitive
arguments only, minimum 1 s interval). Mechanics that spend in-game currency are labelled as such and start off.
A generic script (no learned data) contains none of this code and no remote calls at all.

If the dump fails (no client, bridge limits, timeout, any malformed page) the generic toolkit is delivered and the
warning says learning failed. A partial dump is never used.

## Generic automation without remote evidence

The Automation tab does not guess any remote. It triggers the game's **own client-side interaction
points** (`ProximityPrompt`, `ClickDetector`, touch pickups) through the executor's `fireproximityprompt`,
`fireclickdetector` and `firetouchinterest`, the same entry points a player uses, so the game's own scripts
decide what happens (collect, sell, open, claim). You aim it with comma-separated keywords matched against the
prompt/part names and action text. Prompts mentioning Robux, gamepass, premium, VIP or donations are skipped.
It needs the executor to provide those functions; if one is missing the toggle switches itself off and reports it.

## Failed specific requests now fall back to the toolkit

When a specific request (not "general utility") exhausts its attempts without passing the evidence gates, the
bot used to deliver nothing. It now delivers the toolkit instead, with `requested_feature_built: false`, the last
gate reasons in `build_failure`, and a Discord line saying the requested feature was NOT built. Gates are not
loosened: the failed script is never delivered. The toolkit must itself pass the static checks and the live
startup check, and bridge/executor failures still raise as before. Both `UNIVERSAL_TOOLKIT=0` and
`AUTONOMOUS_GENERAL_FALLBACK=0` turn this off. Tests that asserted the old raise were updated deliberately
(`test_hardening`, `test_request_fulfillment`).

## What this does NOT do

- It does not know a game's remotes, so it cannot run logic that only exists behind them (a feature with no
  prompt, click detector or touch trigger on the client). Specific model-written scripts still need evidence.
- Automation depends on the game exposing its actions as prompts/clicks/touches near the player; games that
  use custom GUI buttons or server-validated distance/cooldown checks may ignore it.
- Games that overwrite Humanoid/Camera/Lighting from their own scripts, use custom character controllers,
  or run server-side checks can still defeat individual features. "Works in every game" is not a claim
  this code can make; it is a baseline that needs no game knowledge.

## Verification actually performed (2026-11-27, Windows, Python 3.12.7, lupa 2.8 / Lua 5.5)

- Full suite, `PYTHONUTF8=1`: 441 tests, the same 7 environmental errors as before the change
  (no `fcntl`/`pytest` on Windows); 67 new tests pass.
- `tests/fixtures/roblox_sim.lua` is a strict model of the Roblox API (unknown members raise, like the
  engine). 171 generic scenario checks and 34 learned-script checks pass: startup, each feature, respawn, game-side resets, player leave,
  malformed server list, library failure, full unload (zero live connections, everything restored).
- Mutation check: thirty-nine deliberately planted bugs (19 toolkit, 20 learning; the path round-trip check has no test that fails without it, because duplicate pruning already catches every ambiguous path in the fake game) (missing restore, leaked connection, property typo,
  unbound render step, ...) are all caught by the scenarios.
- **Not verified:** the dump's wire format against the real bridge (each returned value is truncated at 500 characters by the connector; records are capped at 450 bytes and 6 per page, and the page size is the first thing to tune if a real bridge rejects it), the executor functions the probe needs (`hookmetamethod`, `getnamecallmethod`, `fireproximityprompt`, `fireclickdetector`, `getconnections`), whether the scan fits the bridge's execution limits on large maps, and any behavior inside real Roblox, on a real executor, on UGPhone, or through the live
  Snowy library (an external, mutable dependency). The simulation proves logic and cleanup against a model
  of the API, not that Roblox agrees. Aim smoothing/FOV values are uncalibrated defaults.

## Deploying

The VPS is the source of truth and may be newer than the snapshot these edits were made against
(`scriptbot_live_20261115_1950`). Diff before copying; `pipeline.py`, `discord_app.py` and `config.py` are
edited surgically (see `universal_toolkit.patch`) so they can be re-applied onto a newer tree. Back up first,
run `compileall` and the tests with the venv, restart only when no generation is in flight, then run one
blank-field Generate in a game with no observed contract and confirm the delivered file shows the toolkit
tabs and the `UNIVERSAL TOOLKIT` badge.

## Phase 4: guarantees that are now tested (no uncertainty about what a feature does)

- **Path ambiguity.** Every recorded object's path is resolved back in the client (`FindFirstChild` chain) and must return
  the same object; otherwise the record is dropped and counted (`mismatch`). Paths shared by several objects are dropped too.
  The Discord summary says how many objects were ignored.
- **Proof labels.** Each learned toggle says `seen working: <effect>` only if the probe observed the effect, otherwise
  `NOT seen working, inferred from names`. Spending targets are never probed, so they are always labelled NOT seen.
- **Stale targets.** A destroyed target is never fired from the path cache; a replacement at the same path is found.
  A group with no live targets, or a replay whose remote is gone or changed class, refuses to start or switches itself off
  with a reason (`learn it again`, `no longer exists`, `remote class changed`).
- Tests: 4 added to `tests/test_game_profile.py` (round-trip-only mismatch, stale path cache, vanished remote, wrong class).
  14 planted bugs against these guarantees are all caught by the suite (run `mutate` list from the session notes if you want to repeat).

## Release hygiene

`deploy/zip_rules.py` is shared by `make_zip.py` and `make_zip_stamped.py`: every `.env*` name except `.env.example` is
skipped (the old rule only skipped `.env` and `.env.local`, so `.env.bak*` with live tokens was packed), and the finished zip
is scanned and deleted if any secret-named file got in. Rotate every token that was in `.env.bak*` since 2026-11-11.

## Travel: glide along the path instead of teleporting (new)

Lethal Ape reverted every teleport and every long move (the server checks where a body may be), while the game's own
walking and a Flow script's small CFrame steps along a navmesh path were accepted. Every move the toolkit makes to a
far place now follows that rule: `PathfindingService` waypoints (a straight line of the same small steps when there is
no path), at most `Travel speed` (default 150 studs/s) times a frame time capped at 1/30 s, never a jump. It gives up
after 1.5 s without getting closer; the "Go to nearest target" feature then leaves that target alone for 30 s.
Switching a feature off, arrival and unload all drop the glide's connection. Used by: Go to nearest target, the learned
"Walk to learned targets" cycle, learned enemy attack (which now swings only once in range), and the learned location
buttons ("Go to location", "Back"). Click teleport and "Go to player" stay instant by design.
The Automation tab has a `Travel speed` slider and a `Teleport instead of gliding` toggle for games where the old jump
works. Tests: 5 new simulator scenarios (small steps, path detour, stop on off, teleport mode, stuck give-up, slow frame)
and 9 planted bugs, all caught. Not verified in a real game.

## Learning depth (new)

`game_profile.py` now learns much more than names and a short probe. Every fact says how it is known: *observed*
(the probe or the observation window saw it), *read from a script* (the game's own decompiled client code), or
*inferred* (labels and names). Nothing here is verified on a real server.

1. **The game's own client scripts.** With `getscripts` and `decompile` the learner reads LocalScripts and ModuleScripts
   (up to 80, 35 s, ranked: PlayerGui/PlayerScripts first) and records, as data only (never executed), every
   `:FireServer(...)`, `:InvokeServer(...)` and `.OnClientEvent` with the remote it names and the argument text (80 chars).
   A call is attached to a remote only when exactly one remote has that name; decompiler variables (`v_u_77`) are
   flagged unresolved and never attached. Switch off with `PROFILE_READ_SCRIPTS=0`; with no decompile the summary says so.
2. **Observation.** `PROFILE_OBSERVE_SECONDS` (0-120, default 0 = unattended) watches the game's real remote traffic and
   prompt triggers while someone plays, grouped with counts. A call seen while observing becomes a replay candidate only
   when its name is an action the learner understands, it has plain arguments, and it is not noise, paid, risky, or a
   spending action (hatch, upgrade).
3. **No silent caps.** Candidates are gathered in pools four times the kept size, ranked (verbs, visibility, nearness,
   noise), and a full pool replaces its worst record instead of closing. Every cut is counted per kind in the status and
   the summary. Page limit 160 -> 300 (1,800 records).
4. **More containers.** ReplicatedFirst, Bindable events/functions, seats, attributes of the player, character, tools,
   PlayerGui, Lighting, ReplicatedFirst, and every UI window's texts including closed ones (shop, quests, inventory),
   read without opening or clicking anything.
5. **Memory.** `dumps/<placeId>.json` is now schema 2 (runs, first capture, last 5 run summaries, checksum). A later run
   loads it (rejecting a bad checksum or another place), carries forward probe effects, script call sites and observed
   calls whose target still exists, and says so ("seen in an earlier run"). `profile_vocab.json` keeps label words proven
   by an observed effect across games; a word is used for classification only after two proofs and a 70% agreement.
Tests: tests/test_game_profile_depth.py (52) with 22 planted bugs, all caught; the real decompiler lines in
`test_reads_the_decompiler_output_seen_in_a_real_game` come from a real Lethal Ape probe report.

## Unattended auto-learn (no human needed)

- `AUTO_LEARN=1` (default): Generate with no feature named skips the picker and learns the game itself.
- The observation window (default 30 s when auto-learn is on) is self-driven: after the active probe, the learner
  teleports to interaction points the probe did not touch (prompts and click detectors, nearest first, up to 40,
  risky labels excluded), triggers them, records the game's own remote calls, then returns to where it started.
  Nobody has to play. If a person does play during the window, their traffic is recorded too.
- Summary line: "triggered N more interaction point(s) by itself". With `PROFILE_ACTIVE_PROBE=0` nothing is triggered.
- Limits: a server that reverts teleports may hide effects; prompts with a hold need `fireproximityprompt` to honour
  the hold (executor dependent). Not verified on a real server.

## Findings from the first real-server runs (Delta mobile, Lethal Ape / Be The Monster)

- The connector clips every returned string at 500 characters: the scan status is now returned as several short values.
- Non-printable bytes arrive as `\xNN` (not valid JSON): decoded before parsing.
- Queue/match controls ("Quick Play", "Play", "Join", ...) and anything whose parent names look risky are never triggered.
- Client-side teleports are blocked while probing and counted; movement/camera remotes are not evidence of an effect.
- Paths shared by many identical objects (dozens of pickups) are kept as one group record with a copy count (`cp`) and the
  generated script acts on every copy (`multi`), refreshing the list every few seconds.
- A breadcrumb is written to `sb_probe_crumb.txt` before each control is triggered. If the scan dies (the player left the
  place), the pipeline reads it, remembers the control in `data/profile_deny.json` and skips it next time.
- Not yet verified on a real server: the farm built from learned scrap groups (the scrap prompts live in the main place).
