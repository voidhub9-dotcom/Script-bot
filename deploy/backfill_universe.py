import json
import os
import urllib.request

DATA = "/home/ubuntu/scriptbot2/data"
PLACE = 74023858073178


def fetch_universe(place_id):
    for host in ("https://apis.roproxy.com", "https://apis.roblox.com"):
        try:
            with urllib.request.urlopen(
                f"{host}/universes/v1/places/{place_id}/universe", timeout=20
            ) as resp:
                data = json.load(resp)
            uid = data.get("universeId")
            if isinstance(uid, int) and uid > 0:
                return uid
        except Exception:
            continue
    return None


def patch(path, key_place, key_uid):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if int(data.get(key_place) or 0) != PLACE:
        return
    if data.get(key_uid):
        return
    uid = fetch_universe(PLACE)
    if not uid:
        return
    data[key_uid] = uid
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=None)
    os.replace(tmp, path)
    print("patched", os.path.basename(path), "universeId =", uid)


patch(os.path.join(DATA, "selected-game.json"), "placeId", "universeId")

sessions = os.path.join(DATA, "sessions")
for name in os.listdir(sessions):
    if name.endswith(".json"):
        patch(os.path.join(sessions, name), "place_id", "universe_id")

uid = fetch_universe(PLACE)
print("place", PLACE, "-> universe", uid)
