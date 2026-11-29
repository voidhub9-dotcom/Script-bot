PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old_start = src.find("                LOG.info(\n                    \"hop: teleport ignored; releasing the client so the phone app \"")
old_end = src.find("                return False\n        except (MCPError, asyncio.TimeoutError, ValueError) as exc:", old_start)
assert old_start != -1 and old_end != -1 and old_start < old_end

new = '''                # Roblox refuses cross-experience teleports, and releasing the
                # client only helps if the phone app actually fires its deep
                # link - which it does not reliably do. Closing a working
                # session would leave the operator with nothing, so report it
                # and keep the current game intact unless explicitly allowed.
                allow_release = os.getenv("HOP_RELEASE_CLIENT", "0").strip() == "1"
                if not allow_release:
                    LOG.warning(
                        "hop: client is in %s but the selected game is %s; "
                        "Roblox blocks the switch and the phone app must open it "
                        "(set HOP_RELEASE_CLIENT=1 to let the bot close the client)",
                        sorted(set(re.findall(r"place=(\\d+)", str(clients)))),
                        target,
                    )
                    return False

                LOG.info(
                    "hop: releasing the client so the phone app can open place %s",
                    target,
                )
                await mcp.call_tool(tool, {key: release})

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
'''
src = src[:old_start] + new + src[old_end:]

if "\nimport re\n" not in src.split("class ")[0] and "import re" not in src[:2000]:
    src = src.replace("import os\n", "import os\nimport re\n", 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("auto-release disabled unless HOP_RELEASE_CLIENT=1")
