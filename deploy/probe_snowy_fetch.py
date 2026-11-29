import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config, load_env
from mcp_client import MCPClient

CODE = r'''
local out = {}
local urls = {
  "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi",
  "https://cdn.jsdelivr.net/gh/0x1s2s/Snowy-Ui-Library@main/SnowyUi",
}
for _, url in ipairs(urls) do
  local ok, res = pcall(function() return game:HttpGet(url) end)
  if ok then
    out[#out + 1] = string.format("%s -> ok len=%d", url:sub(1, 42), #tostring(res))
  else
    out[#out + 1] = string.format("%s -> FAIL %s", url:sub(1, 42), tostring(res):sub(1, 90))
  end
end
local hui = (gethui and gethui()) or game:GetService("CoreGui")
local n = 0
for _, v in ipairs(hui:GetChildren()) do
  if v:IsA("ScreenGui") then n = n + 1 end
end
out[#out + 1] = "coreguis=" .. n
return table.concat(out, " | ")
'''


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    cfg = Config.from_env()
    async with MCPClient(cfg.mcp_url, cfg.mcp_token, timeout=120) as mcp:
        await mcp.list_tools()
        try:
            out = await mcp.call_tool("get-data-by-code", {"code": CODE, "timeout": 60000})
        except Exception as exc:
            out = f"FAILED: {exc}"
        print((out or "")[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
