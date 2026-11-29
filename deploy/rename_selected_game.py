import json
import os

DATA = "/home/ubuntu/scriptbot2/data"
GAME = "Bid-For-An-Egg"
PLACE = 85834455114754

sel = os.path.join(DATA, "selected-game.json")
if os.path.isfile(sel):
    with open(sel, encoding="utf-8") as handle:
        payload = json.load(handle)
    if str(payload.get("game", "")).startswith("place "):
        payload["game"] = GAME
        with open(sel, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        print("selection renamed")

sessions = os.path.join(DATA, "sessions")
for name in os.listdir(sessions):
    if not name.endswith(".json"):
        continue
    path = os.path.join(sessions, name)
    try:
        with open(path, encoding="utf-8") as handle:
            session = json.load(handle)
    except (OSError, ValueError):
        continue
    if int(session.get("place_id") or 0) != PLACE:
        continue
    if str(session.get("game", "")).startswith("place "):
        session["game"] = GAME
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(session, handle, ensure_ascii=False, indent=2)
        print("renamed", name)
