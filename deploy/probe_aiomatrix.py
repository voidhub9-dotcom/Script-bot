import asyncio
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp


async def attempt(label, url, **kwargs):
    connector = kwargs.pop("connector", None)
    timeout = aiohttp.ClientTimeout(total=12, sock_connect=6)
    start = time.time()
    try:
        if connector is None:
            connector = aiohttp.TCPConnector(force_close=True)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as http:
            async with http.get(url, headers={"User-Agent": "scriptbot/1.0"}) as resp:
                body = await resp.read()
        print(f"{label} OK {resp.status} {len(body)}B {time.time()-start:.1f}s", flush=True)
    except Exception as exc:
        print(f"{label} EXC {type(exc).__name__} {str(exc)[:120]} {time.time()-start:.1f}s", flush=True)


async def main() -> int:
    print("AF_INET =", int(socket.AF_INET), flush=True)
    base = "https://apis.roblox.com/search-api/omni-search?searchQuery=test&sessionId=x&pageType=all"
    await attempt("default-roblox", base)
    await attempt(
        "afinet-roblox", base,
        connector=aiohttp.TCPConnector(family=socket.AF_INET, force_close=True),
    )
    await attempt(
        "example", "https://example.com/",
        connector=aiohttp.TCPConnector(force_close=True),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
