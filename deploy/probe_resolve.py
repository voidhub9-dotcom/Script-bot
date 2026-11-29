import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp

import roblox


async def main() -> int:
    async with roblox.make_session() as http:
        for query in ("blox fruits", "Blox Fruits"):
            try:
                ref = await roblox.search_place(http, query)
            except Exception as exc:
                print(query, "EXC", type(exc).__name__, exc)
                continue
            if ref is None:
                print(query, "-> None")
            else:
                print(query, "->", ref.place_id, "|", (ref.name or "")[:50])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
