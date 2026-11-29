# Remote-call evidence hardening (2026-11-09)

This change closes a gap in the generation and revision gates: their existing
`remote_contract_issues` inspection covered direct `:FireServer` / `:InvokeServer`
syntax but missed literal `safeFire(Remotes.X, ...)` and
`safeInvoke(Remotes.X, ...)` wrappers. The new check rejects helper calls that
have no resolved path, an incompatible current observed remote class, or no
matching passive call-argument shape. It does not activate remotes, learn
unobserved argument values, or claim that an observed call produces the desired
server-side effect.

**Tradeoff:** scripts using variable arguments, indirect helpers, or previously
unobserved remote calls may be rejected even if they are valid. This is safer
than delivering unverified capabilities as working. Broader support requires
controlled, authorized before/after observation and a reviewed test contract,
not blind calls to guessed remotes. The bounded 64-object inventory still cannot
claim to contain every game remote; missing inventory records are not proof of
absence. No private server code is extracted.

Run a read-only offline check with:

```bash
python deploy/evidence_coverage_report.py path/to/script.lua \
  --inventory data/intelligence/PLACE_ID.json \
  --observations path/to/passive_observations.json \
  --output /tmp/scriptbot-remote-audit.json
```

The optional observations file must be an array of passive records with exact
`placeId`, `jobId`, `path`, `class`, `method`, and `argumentTypes` matching the
current inventory. Do not fabricate observations. The command never runs Lua.

Test before deployment:

```bash
python -m pytest -q tests/test_helper_remote_contract.py tests/test_evidence_coverage.py
python -m compileall -q feature_contracts.py deploy/evidence_coverage_report.py
```

Stage and diff `feature_contracts.py` and the report command against the live
VPS first; do not blindly overwrite newer source. Preserve `.env`, runtime
data, bridge and UGPhone APK. Deploy only while all generation is idle, then
exercise one complete run and verify that failed remote contracts do not get
delivered. Roll back both files if legitimate supported calls are incorrectly
rejected, preserving diagnostic logs for a targeted fix.
