PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

start = src.find("    async def hop_client(")
end = src.find("    async def status(self) -> str:")
assert start != -1 and end != -1 and start < end

new = '''    async def hop_client(self, place_id: int, timeout: float = 120.0) -> bool:
        """Get the executor out of its current game so the new one can be joined.

        JoinKeeper only fires deep links while Roblox is not foreground, so it
        cannot switch games by itself once a client is in one. Roblox's own
        cross-experience teleport is refused by most games (silent no-op), so
        the reliable path is: try teleport, then release the client and let the
        phone app open the selected place on its next poll.

        `execute` is fire-and-forget, so progress is confirmed via list-clients.
        """
        target = int(place_id)
        teleport = (
            "local ok,err=pcall(function() "
            "game:GetService('TeleportService'):Teleport(%d) "
            "end) "
            "if ok then return 'hop-sent' end return 'hop-failed:'..tostring(err)"
        ) % target
        release = (
            "local ok,err=pcall(function() game:Shutdown() end) "
            "if ok then return 'released' end return 'release-failed:'..tostring(err)"
        )

        def place_of(clients: str) -> str:
            return str(clients)

        try:
            async with self._mcp() as mcp:
                await mcp.list_tools()
                tool = mcp.find_tool("execute", "execute-file", "execute_file")
                if not tool:
                    return False
                key = mcp.arg_key(tool, "code", "content", "source", "script")
                if not key:
                    return False

                reply = str(await mcp.call_tool(tool, {key: teleport}))
                LOG.info("hop: dispatch reply %s", reply[:120])
                if "hop-failed" in reply:
                    LOG.warning("hop: teleport rejected: %s", reply[:200])

                deadline = asyncio.get_running_loop().time() + 30.0
                while asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    if str(target) in place_of(clients):
                        LOG.info("hop: client reached place %s", target)
                        return True

                LOG.info(
                    "hop: teleport ignored; releasing the client so the phone app "
                    "can open place %s", target
                )
                await mcp.call_tool(tool, {key: release})

                # `execute` returns before Lua runs, so never judge by its reply:
                # watch the client until it lands on the target or disappears.
                deadline = asyncio.get_running_loop().time() + timeout
                released = False
                while asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    text = place_of(clients)
                    if str(target) in text:
                        LOG.info("hop: client is now in place %s", target)
                        return True
                    if "no roblox client" in text.lower():
                        if not released:
                            LOG.info("hop: client released; waiting for the phone app to join")
                            released = True
                        continue
                LOG.warning("hop: no client in place %s within %.0fs", target, timeout)
                return False
        except (MCPError, asyncio.TimeoutError, ValueError) as exc:
            LOG.warning("hop: %s", exc)
            return False

'''

src = src[:start] + new + src[end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("hop_client finalised")
