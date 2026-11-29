import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config, load_env
from mcp_client import MCPClient

CODE = 'return tostring(game.PlaceId)..","..tostring(game.GameId)'


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    cfg = Config.from_env()
    async with MCPClient(cfg.mcp_url, cfg.mcp_token, timeout=60) as mcp:
        await mcp.list_tools()
        tool = mcp.find_tool("get-data-by-code")
        key = mcp.arg_key(tool, "code")
        raw = await mcp.call_tool(tool, {key: CODE})
    print("RAW REPR:", repr(raw)[:400])
    payload = raw.strip().splitlines()[-1]
    print("PAYLOAD:", repr(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
