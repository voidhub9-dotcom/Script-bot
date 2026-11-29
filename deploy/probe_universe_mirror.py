import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import roblox

PID = 85834455114754
URLS = [
    f"https://apis.roproxy.com/universes/v1/places/{PID}/universe",
    f"https://apis.roblox.com/universes/v1/places/{PID}/universe",
    f"https://games.roproxy.com/v1/games?universeIds=0",
]


async def main() -> int:
    async with roblox.make_session() as http:
        for url in URLS:
            try:
                data = await roblox._get_json(http, url)
            except Exception as exc:
                data = f"EXC {type(exc).__name__}"
            print(url.split("/")[2], "->", str(data)[:180])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
