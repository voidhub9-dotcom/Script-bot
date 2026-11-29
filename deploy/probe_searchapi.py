import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp
from urllib.parse import quote


async def main() -> int:
    urls = [
        "https://apis.roblox.com/search-api/omni-search?searchQuery=blox%20fruits&sessionId=scriptbot&pageType=all",
        "https://games.roblox.com/v1/games/list?model.keyword=blox%20fruits&model.maxRows=10",
    ]
    async with aiohttp.ClientSession() as http:
        for url in urls:
            try:
                async with http.get(
                    url,
                    headers={"User-Agent": "scriptbot"},
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    body = await resp.read()
                print(url.split("?")[0], "->", resp.status, len(body), "bytes")
                print("head:", body[:300])
            except Exception as exc:
                print(url.split("?")[0], "EXC", type(exc).__name__, exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
