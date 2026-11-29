import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))

from aiohttp import web

import test_mcp
from mcp_client import MCPClient


async def main() -> int:
    bridge = test_mcp.MockBridge()
    runner = web.AppRunner(bridge.web)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 16399)
    await site.start()
    try:
        async with MCPClient("http://127.0.0.1:16399/mcp", timeout=15) as mcp:
            await mcp.list_tools()
            tool = mcp.find_tool("get-data-by-code", "data-by-code")
            print("tool:", tool)
            key = mcp.arg_key(tool, "code", "source", "script")
            print("key:", key)
            import pipeline
            code = pipeline.Pipeline._SPY_READ_LUA
            print("sends bsy?", "SBSpy" in code)
            out = await mcp.call_tool(tool, {key: code})
            print("raw:", repr(out)[:300])
    finally:
        await runner.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
