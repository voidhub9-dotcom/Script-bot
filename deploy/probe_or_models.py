import json
import sys
import urllib.request


def main() -> int:
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/models",
        headers={"User-Agent": "scriptbot/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    rows = []
    for model in data.get("data", []):
        mid = str(model.get("id", ""))
        name = str(model.get("name", ""))
        if "coder" in mid.lower() or "coder" in name.lower():
            rows.append((mid, name))
    print("coder models:", len(rows))
    for mid, name in rows[:40]:
        print(f"  {mid}  |  {name}")
    hits = [r for r in rows if "qwen3" in (r[0] + r[1]).lower()]
    print("\nqwen3 coder matches:", len(hits))
    for mid, name in hits:
        print("  ", mid, "|", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
