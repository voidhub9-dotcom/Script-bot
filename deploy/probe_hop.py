import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config, load_env
from mcp_client import MCPClient

TARGET = 74023858073178

CODE = """
local out = {}
local TS = game:GetService("TeleportService")
local plr = game:GetService("Players").LocalPlayer

local ok1, err1 = pcall(function() return TS:Teleport(%d) end)
out[#out+1] = "Teleport(place) -> " .. tostring(ok1) .. " " .. tostring(err1):sub(1, 80)

local ok2, err2 = pcall(function() return TS:Teleport(%d, plr) end)
out[#out+1] = "Teleport(place, plr) -> " .. tostring(ok2) .. " " .. tostring(err2):sub(1, 80)

local ok3, err3 = pcall(function()
    local opt = Instance.new("TeleportOptions")
    opt:SetServerType("Public")
    return TS:Teleport(%d, plr, opt)
end)
out[#out+1] = "Teleport(opt Public) -> " .. tostring(ok3) .. " " .. tostring(err3):sub(1, 80)

return table.concat(out, " | ")
""" % (TARGET, TARGET, TARGET)


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    cfg = Config.from_env()
    async with MCPClient(cfg.mcp_url, cfg.mcp_token, timeout=120) as mcp:
        await mcp.list_tools()
        tool = mcp.find_tool("execute", "execute-file")
        key = mcp.arg_key(tool, "code", "content", "source", "script")
        try:
            out = await mcp.call_tool(tool, {key: CODE})
        except Exception as exc:
            out = f"FAILED: {exc}"
        print((out or "")[:1500])
        gd = mcp.find_tool("get-data-by-code")
        if gd:
            k2 = mcp.arg_key(gd, "code")
            try:
                out2 = await mcp.call_tool(gd, {k2: CODE})
            except Exception as exc:
                out2 = f"FAILED: {exc}"
            print("---- get-data-by-code ----")
            print((out2 or "")[:1500])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
