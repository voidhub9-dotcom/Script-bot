import json
import os
import sys

DATA = "/home/ubuntu/scriptbot2/data"
PLACE = 85834455114754
UNIVERSE = 10764431554
GAME = "Bid-For-An-Egg"

changed = []

sel = os.path.join(DATA, "selected-game.json")
if os.path.isfile(sel):
    with open(sel, encoding="utf-8") as handle:
        payload = json.load(handle)
    if payload.get("universeId") != UNIVERSE:
        payload["universeId"] = UNIVERSE
        payload["game"] = payload.get("game") or GAME
        tmp = sel + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        os.replace(tmp, sel)
        changed.append("selected-game.json")

for name in os.listdir(os.path.join(DATA, "sessions")):
    if not name.endswith(".json"):
        continue
    path = os.path.join(DATA, "sessions", name)
    with open(path, encoding="utf-8") as handle:
        session = json.load(handle)
    if int(session.get("place_id") or 0) != PLACE:
        continue
    dirty = False
    if session.get("universe_id") != UNIVERSE:
        session["universe_id"] = UNIVERSE
        dirty = True
    if not session.get("game") or str(session.get("game")).startswith("place "):
        session["game"] = GAME
        dirty = True
    if dirty:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(session, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        changed.append(name)

print("updated:", ", ".join(changed) or "nothing")
print(open(sel, encoding="utf-8").read() if os.path.isfile(sel) else "no selection file")
