import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))

from aiohttp import web

import test_mcp
from mcp_client import MCPClient
import pipeline


async def main() -> int:
    bridge = test_mcp.MockBridge()
    runner = web.AppRunner(bridge.web)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 16398)
    await site.start()
    try:
        async with MCPClient("http://127.0.0.1:16398/mcp", timeout=15) as mcp:
            await mcp.list_tools()
            tool = mcp.find_tool("get-data-by-code", "data-by-code")
            raw = await mcp.call_tool(tool, {"code": pipeline.Pipeline._SPY_READ_LUA})
            print("RAW:", ascii(raw[:160]))
            lines = pipeline.Pipeline._parse_client_values(raw)
            print("PARSED:", [ascii(v)[:80] for v in lines])
    finally:
        await runner.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
