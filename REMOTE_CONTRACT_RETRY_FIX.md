# Remote contract retry hardening

This is a targeted offline-tested source patch based on `scriptbot_public_game_research_20261109.zip` (the newest available source package in the current environment), not a direct change to the live Oracle VPS.

## Problem addressed

- Generated `remote:InvokeServer(...)` and `remote:FireServer(...)` calls had no exact-path argument observation.
- Model invented `Remotes.Offline` without defining it.
- The model continued repairing source code, although no amount of rewriting could establish missing game-session evidence.

## Changes

- `remote_allowlist.py`: builds a bounded, current-session-only manifest of exact paths, remote methods and observed argument *types*. Paths and calls are not asserted to have verified effects.
- `pipeline.py`: includes this manifest in both Generate and Fix prompts. When remote contract issues exist **and no current-session typed remote calls were observed**, saves the rejected script and stops that repair loop without more OpenRouter model requests.
- `tests/test_remote_allowlist.py`: tests proper evidence scoping, stale server rejection and bounded fail-fast behavior.

This update does **not** synthesize remote arguments, infer methods from names, guarantee outcomes or remove the stringent live verification gate. It does not repair a game mechanic that cannot be observed from the client. It does not change the Android or bridge programs.

## Installation

Back up the live ScriptBot first. Compare the two changed Python files against their live counterparts and merge carefully if the VPS has newer changes. Preserve `.env`, `.venv`, `data/` and all bridge/Android files. Do not restart while generation is active.

After staging and merging, run:

```bash
cd /home/ubuntu/scriptbot
.venv/bin/python -m unittest discover -s tests -p 'test_remote_allowlist.py' -v
.venv/bin/python -m compileall -q pipeline.py remote_allowlist.py
sudo systemctl restart scriptbot.service
sudo journalctl -u scriptbot.service -n 50 --no-pager
```

Only restart once no run is active. If actual gameplay observation is missing, expect an actionable failure or a clearly labeled read-only fallback, not a claim of verified gameplay automation.
