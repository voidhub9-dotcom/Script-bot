import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import roblox


async def main() -> int:
    async with roblox.make_session() as http:
        url = (
            "https://apis.roblox.com/search-api/omni-search"
            "?searchQuery=blox%20fruits&sessionId=scriptbot&pageType=all"
        )
        try:
            async with http.get(url) as resp:
                body = await resp.read()
            print("omni:", resp.status, len(body))
            print(body[:600])
        except Exception as exc:
            print("omni EXC", type(exc).__name__, exc)
        url2 = "https://games.roblox.com/v1/games/list?model.keyword=blox%20fruits&model.maxRows=10"
        try:
            async with http.get(url2) as resp:
                body = await resp.read()
            print("legacy:", resp.status, len(body))
            print(body[:600])
        except Exception as exc:
            print("legacy EXC", type(exc).__name__, exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
