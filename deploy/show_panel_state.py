import json
import os
import urllib.request

DATA = "/home/ubuntu/scriptbot2/data"


def panel() -> None:
    url = "https://berry-fabulous-unexpected-union.trycloudflare.com/api/panel"
    with urllib.request.urlopen(url, timeout=25) as resp:
        print("PANEL:", resp.read().decode()[:400])


def selected() -> None:
    path = os.path.join(DATA, "selected-game.json")
    if not os.path.isfile(path):
        print("SELECTED: missing")
        return
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    print("SELECTED:", data.get("game"), data.get("placeId"), data.get("updatedAt"))


def sessions() -> None:
    folder = os.path.join(DATA, "sessions")
    rows = []
    for name in os.listdir(folder):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        rows.append(
            (
                data.get("updated_at", ""),
                name.replace(".json", ""),
                str(data.get("game"))[:40],
                data.get("place_id"),
            )
        )
    rows.sort(reverse=True)
    print("SESSIONS (newest first):")
    for updated, channel, game, place in rows[:5]:
        print(f"  {updated} | ch={channel} | {game} | place={place}")


def main() -> int:
    panel()
    selected()
    sessions()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
