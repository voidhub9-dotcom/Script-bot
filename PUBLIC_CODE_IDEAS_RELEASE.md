# Public readable Lua idea research

ScriptBot's public research now queries GitHub repository metadata, ScriptBlox's public search API, and optional RScripts metadata/source search (`RSCRIPTS_API_KEY` configured privately). Brave can optionally supplement links.

For ScriptBlox and RScripts, the system examines **only small, inline public readable script text** returned by the search API. It never executes, imports, or republishes scripts; rejects loaders, heavily encoded or oversized source; and discards the original Lua after extracting broad feature-name hypotheses. Attribution links remain attached. ScriptBlox requires visible attribution for API integrations: present **Powered by ScriptBlox.com** where its results are displayed.

The research is untrusted. A feature inferred from a public snippet is only an *idea*, never proof that a remote call, argument shape or behavioral outcome works. Game evidence and live startup/feature verification are unchanged. No site credentials are shipped. The RScripts API requires a separate private key and is optional. This upgrade has not been tested against live sites or UGPhone.

## Deployment

Compare source against the running VPS before applying changes. Stage and test the Python source on the same interpreter and dependencies, preserve `.env`, `data/`, the Android app and bridge, and do not restart the bot during a generation. Updated files: `game_web_research.py`, `public_code_ideas.py`, `pipeline.py`, `tests/test_public_code_ideas.py`.
