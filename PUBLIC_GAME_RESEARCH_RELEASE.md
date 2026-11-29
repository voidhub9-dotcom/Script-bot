# Public Game Research — staging release

## Purpose
When the user leaves the feature field blank and chooses Generate, the picker now supplements the existing **live Roblox game scan** with public script research metadata. It does **not** execute or download third-party Lua and does not treat public claims as evidence of remote arguments, valid game behavior, or a verified feature.

## Sources
- GitHub public repository search metadata: works without an API key, subject to GitHub search rate limits. The search uses the resolved Roblox game title.
- Optional Brave Search API for public script-site / GitHub search results: configure `BRAVE_SEARCH_API_KEY` privately on the VPS. This is separate from OpenRouter billing, and Brave may charge for queries according to its plan.
- Website results are restricted to an explicit domain allowlist (`github.com`, `scriptblox.com`, `robloxscripts.com`), with HTTPS only.

Only result titles, short descriptions, and links are saved, with `untrusted_public_claim` labels. No automatic browser visit, source-code retrieval, download, compilation, or execution.

## Configuration
In the existing `.env` (do not overwrite existing tokens):

```dotenv
GAME_WEB_RESEARCH_ENABLED=1
# Optional; leave unset to use only GitHub public search
# BRAVE_SEARCH_API_KEY=...
```

A six-hour cache is stored at `data/research/<placeId>.json`. A cached result is only reused for the same game title and place ID. If research fails or is rate limited, live discovery and the picker continue without research. Place IDs with no resolved name skip web search to reduce unrelated matches.

## What the user sees
Research-derived goals appear as `Potential: ...` entries labeled `Public research · unverified`, distinct from in-game objects. Selected goals retain their source URL, short public summary, and hypothesis status for the AI generation prompt. The existing verification gates are unchanged, and a title or source link is never permission to invent a remote call.

## Rollout
Stage this source archive separately from `/home/ubuntu/scriptbot`, compare changes with production, and keep `.env`, `.venv`, `data`, the MCP bridge, and JoinKeeper unchanged. Do not restart `scriptbot.service` during an active run. Test the picker with a named game before enabling optional paid search.

## Limitations
This searches public indexed metadata, not every script website. Results can be obsolete, unsafe, mislabeled, or for another game with a similar name. Public scripts may violate Roblox/game rules, and metadata never proves functionality. Full Discord and UGPhone functionality has not been live tested here. Existing normal script validation and live verification are still required.
