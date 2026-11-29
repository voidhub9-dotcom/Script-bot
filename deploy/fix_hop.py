PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

start = src.find("    async def hop_client(self, place_id: int) -> bool:")
end = src.find("    async def status(self) -> str:")
assert start != -1 and end != -1 and start < end

new = '''    async def hop_client(self, place_id: int, timeout: float = 75.0) -> bool:
        """Move the connected executor to another place via TeleportService.

        JoinKeeper only fires deep links while Roblox is not foreground, so it
        cannot switch games on its own once a client is in one. The bridge can.

        `execute` is fire-and-forget (it reports "scheduled"), so success is
        confirmed by watching list-clients for a client in the target place.
        """
        target = int(place_id)
        code = (
            "local ok,err=pcall(function() "
            "game:GetService('TeleportService'):Teleport(%d) "
            "end) "
            "if ok then return 'hop-sent' end return 'hop-failed:'..tostring(err)"
        ) % target
        try:
            async with self._mcp() as mcp:
                await mcp.list_tools()
                tool = mcp.find_tool("execute", "execute-file", "execute_file")
                if not tool:
                    return False
                key = mcp.arg_key(tool, "code", "content", "source", "script")
                if not key:
                    return False
                reply = str(await mcp.call_tool(tool, {key: code}))
                LOG.info("hop: dispatch reply %s", reply[:120])
                if "hop-failed" in reply:
                    LOG.warning("hop: teleport rejected by the client: %s", reply[:200])
                    return False
                deadline = asyncio.get_running_loop().time() + timeout
                while asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    if str(target) in str(clients):
                        LOG.info("hop: client reached place %s", target)
                        return True
                LOG.warning("hop: client did not reach place %s within %.0fs", target, timeout)
                return False
        except (MCPError, asyncio.TimeoutError, ValueError) as exc:
            LOG.warning("hop: %s", exc)
            return False

'''

src = src[:start] + new + src[end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("hop_client rewritten")
