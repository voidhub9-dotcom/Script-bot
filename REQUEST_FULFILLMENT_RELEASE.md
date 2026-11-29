# ScriptBot Request Fulfillment + Deterministic Snowy Integration

**Status:** offline-tested release candidate. No VPS, OpenRouter, Discord, or UGPhone deployment was performed. Do not mistake structural success for gameplay verification.

## The bug addressed

The 27-line General Utility script generated for place `77922212238973` contained nothing but Snowy initialization, the Settings tab and an Unload button. It passed prior structural tests, but did not fulfill the user's request. The updated pipeline separately validates request fulfillment.

## Default behavior (no new configuration needed)

* For **General Utility**, gather current game evidence and propose up to five candidate actions from **current-session observed remote calls** with exact matching remote type/path and argument shapes.
* If none exist, stop **before spending an AI request**, with an explanation. This is deliberately strict: remote names or guessed semantics are not evidence; an incomplete scan does not prove a game lacks useful mechanics. Normal gameplay may need to occur to collect passive calls. For a read-only display feature that requires no remotes, issue a specific request instead.
* Qwen sees the candidate evidence with explicit disclaimers about unverified behavior.
* After generating, reject shell-only results and reject General Utility scripts whose code does not call any of the observed planned actions.
* Existing structural, remote argument contract, Snowy startup, and live checks still apply. Rejected code is saved through the existing diagnostic flow.
* Attach `request_fulfillment` to the existing per-script feature audit payload. This is static evidence, NOT a behavior-success claim.
* For an explicit **gameplay** request such as Auto Farm, reject a Settings-only shell. Explicit read-only or status displays remain permitted.

## Deterministic shell (EXPERIMENTAL / opt-in)

The pre-existing `snowy_shell.py` has now been integrated into the Generate pipeline as an optional alternative for **General Utility** requests:

```dotenv
DETERMINISTIC_SNOWY_SHELL=1
```

When enabled, the AI is asked for **one** small feature factory module. The Python application assembles that module into the fixed Snowy startup, Settings and cleanup shell. The candidate must contain a call to the *specific* selected remote from the current evidence, and it must pass all pre-existing checks. It **does not** automatically trigger gameplay actions: the player must press Run. The module source is NOT sandboxed, and static checks cannot prove runtime semantics.

**Do not enable this in production without testing it on the current live Snowy library and UGPhone.** The default is `0` to keep the known legacy UI-generation path intact. This opt-in path currently generates one evidenced module per script, not five; future expansion should wait for real acceptance data.

## Run read-only inspection

```bash
cd /home/ubuntu/scriptbot
.venv/bin/python deploy/fulfillment_report.py /path/to/file.lua --request 'general utility'
# Add --inventory data/intelligence/<placeId>.json and --observations <current-observations.json> to link current call evidence.
```

The CLI exits nonzero when request fulfillment fails. With no attached current observations, it reports missing evidence rather than inventing a successful gameplay result.

## Deployment safety

1. Preserve existing VPS source, `.env`, `.venv`, `data/`, Android APK and MCP bridge. Do not restart an active run.
2. Compare the supplied code with the current deployed files. This package is based on `scriptbot_intelligent_ai_router_20261109.zip` and may not include subsequent live fixes.
3. Stage the updated Python source and tests. Use the existing validated release/apply tooling only after checking its manifest scope against the live system.
4. Run `python -m pytest -q tests/test_request_fulfillment.py tests/test_generation_guard.py tests/test_prompts.py` and then the available project tests.
5. Keep `DETERMINISTIC_SNOWY_SHELL=0` for the first smoke test. Confirm a General Utility empty shell fails and a previously working explicit status request still completes.
6. For testing the experimental mode, set `DETERMINISTIC_SNOWY_SHELL=1` in staging, collect a valid current-session remote observation, and generate one module. Verify UI load, hook/unload, expected remote class, no startup side effects, and behavior manually.
7. If anything regresses, roll back the staged source; do not overwrite persistent data.

## Remaining limits

The feature plan is not a fixed whitelist, but it is deliberately limited to live observed calls and name hints. This can fail to find legitimate client-only and never-observed mechanics. Remote observation and successful loading do NOT prove a feature does what its name implies. The new gate eliminates the known empty-shell false success, not all possible deceptive implementations. No automated irreversible gameplay tests or server-only inspection were added.
