PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''                deadline = asyncio.get_running_loop().time() + timeout
                while asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    if str(target) in str(clients):
                        LOG.info("hop: client reached place %s", target)
                        return True
                LOG.warning("hop: client did not reach place %s within %.0fs", target, timeout)
                return False'''

new = '''                deadline = asyncio.get_running_loop().time() + min(timeout, 30.0)
                while asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    if str(target) in str(clients):
                        LOG.info("hop: client reached place %s", target)
                        return True

                # Most games refuse third-party teleports, so the call above is a
                # silent no-op. Release the client instead: once Roblox closes,
                # JoinKeeper's next poll fires the deep link for the new game.
                LOG.info(
                    "hop: teleport refused or ignored; releasing the client so the "
                    "phone app can open place %s",
                    target,
                )
                release = (
                    "local ok,err=pcall(function() game:Shutdown() end) "
                    "if ok then return 'released' end return 'release-failed:'..tostring(err)"
                )
                reply = str(await mcp.call_tool(tool, {key: release}))
                LOG.info("hop: release reply %s", reply[:120])
                if "released" not in reply:
                    LOG.warning("hop: could not release the client: %s", reply[:200])
                    return False
                # Confirm the client actually dropped; the app takes over from here.
                for _ in range(6):
                    await asyncio.sleep(5)
                    clients = await self._safe(mcp, ("list-clients", "clients"))
                    if str(target) in str(clients):
                        LOG.info("hop: client rejoined directly in place %s", target)
                        return True
                    if "no roblox client" in str(clients).lower():
                        LOG.info("hop: client released; waiting for the phone app to join")
                        return True
                return False'''

assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("hop falls back to releasing the client")
