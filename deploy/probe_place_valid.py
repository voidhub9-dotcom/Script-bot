import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import roblox

PLACES = [85834455114754, 114326934417838]


async def main() -> int:
    async with roblox.make_session() as http:
        for pid in PLACES:
            try:
                uni = await roblox._get_json(
                    http, f"https://apis.roblox.com/universes/v1/places/{pid}/universe"
                )
            except Exception as exc:
                uni = f"EXC {type(exc).__name__}"
            print(f"place {pid} -> universe: {uni}")
            uid = None
            if isinstance(uni, dict):
                uid = uni.get("universeId")
            if isinstance(uid, int):
                games = await roblox._get_json(
                    http, f"https://games.roblox.com/v1/games?universeIds={uid}"
                )
                rows = (games or {}).get("data") if isinstance(games, dict) else None
                if rows:
                    row = rows[0]
                    print(f"   name={row.get('name')!r} creator={row.get('creator', {}).get('name')!r} playing={row.get('playing')}")
                else:
                    print("   game lookup empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
