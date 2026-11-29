# Public PLAY surface recovery — 2026-11-10

Fixes an overly aggressive `CanTouch` gate that prevented the universal matchmaking engine from attempting menu-driven queue entrances. `CanTouch=false` is not proof that a scripted or position-triggered interaction cannot exist.

Both inventory and navigation now allow a non-touchable floor surface **only** if a nearby world-space sign explicitly says PLAY/START and no nearby reserved/private/shop/VIP sign applies. Touchable floors retain scoring priority. The rest of the navigation, staged live GUI handling and same-universe teleport proof are unchanged. This does **not** bypass game queues or prove that any specific surface opens the menu; the server must still perform matchmaking and a real place transition.

Deploy: back up the running `auto_queue.py` and `pipeline.py`; copy only those files into the ScriptBot installation, keeping `.env`, MCP, JoinKeeper and services intact; restart the Python service when idle. Roll back by restoring the two backed-up files. Live UGPhone testing is required.
