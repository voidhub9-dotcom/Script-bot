# ScriptBot — Autonomous Investigation (staging release)

This update makes an extra **bounded, read-only** investigation pass when a general-utility request has no current-session observed remote-call contract. It does **not** call FreeBuff, invent missing remote arguments, or automatically exercise gameplay actions.

## Behavior

1. Existing context collection and game-intelligence scan run normally.
2. If no observed call contract is available, the bot searches the **same confirmed place and server job** for additional relevant client-visible objects, using sanitized game-title words and observed remote names.
3. Each targeted search has a bounded duration, and only exact-path metadata from the matching server session may be merged.
4. Any new contracts already backed by observations are eligible for the normal Qwen generation path. **An object discovered by name alone is not a remote-call contract**.
5. If evidence remains insufficient, the existing limited read-only hub may be delivered and is clearly labeled as not fulfilling gameplay automation.

## Limitations

- There is no reliable, legitimate method for discovering every remote's server-only semantics from a client. The tool does not claim to provide that.
- A passive remote observer may record no actions; additional object scans cannot manufacture remote argument schemas.
- The read-only fallback remains an explicit partial result. It must not be considered successful fulfillment of a gameplay automation request.
- No guarantee of functioning third-party gameplay features without controlled, authorized testing.

## Files modified

- `pipeline.py`: add bounded investigation before default read-only fallback; include evidence report on fallback.
- `autonomous_investigation.py`: new standalone read-only investigation engine.
- `tests/test_autonomous_investigation.py`: session, timeout, and merge regression tests.

## Local checks

- 175 available unittest checks passed, including five new investigation tests.
- Full unittest discovery had three import errors because `discord.py` and `lupa` were unavailable. No live Discord/MCP/UGPhone test was performed.

## Deploy safely

Stage this ZIP next to the current VPS version, diff `pipeline.py` and the new module against the deployed installation, back up current sources, and leave `.env`, `.venv`, `data/`, Android and MCP bridge intact. Deploy only while no generation is active, then use `python -m unittest tests.test_autonomous_investigation tests.test_request_fulfillment`. Verify a live General Utility request and read the explicit investigation/fallback progress. Roll back to the source backup if the live flow regresses.
