import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp


async def main() -> int:
    print("proxy env:", {k: v for k, v in os.environ.items() if "proxy" in k.lower()})
    print("aiohttp:", aiohttp.__version__)
    url = "https://apis.roblox.com/search-api/omni-search?searchQuery=blox%20fruits&sessionId=x&pageType=all"
    for label, kwargs in [
        ("plain", {}),
        ("noenv", {"trust_env": True}),
    ]:
        try:
            conn = aiohttp.TCPConnector(family=4, limit=1, force_close=True)
            timeout = aiohttp.ClientTimeout(total=15, sock_connect=6)
            async with aiohttp.ClientSession(connector=conn, timeout=timeout) as http:
                async with http.get(url, headers={"User-Agent": "scriptbot/1.0"}) as resp:
                    body = await resp.read()
            print(label, "->", resp.status, len(body))
            break
        except Exception as exc:
            print(label, "EXC", type(exc).__name__, exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
