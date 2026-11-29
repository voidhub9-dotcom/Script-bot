PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''            if verify and not client_name:
                raise VerificationFailed(["No client connected to the requested game; live verification cannot run."])'''

new = '''            if verify and not client_name:
                elsewhere = await self._connected_place_hint()
                raise VerificationFailed([
                    "No client connected to the requested game; live verification cannot run.",
                    elsewhere,
                ])'''

count = src.count(old)
print("occurrences:", count)
assert count >= 1
src = src.replace(old, new)
print("patched", count, "call sites")

helper = '''    async def _connected_place_hint(self) -> str:
        """Describe where the executor actually is, so the error is actionable."""
        try:
            async with self._mcp() as mcp:
                await mcp.list_tools()
                raw = await self._safe(mcp, ("list-clients", "clients"))
        except Exception:
            return "Executor: unknown (bridge unreachable)."
        places = sorted(set(re.findall(r"place=(\\d+)", str(raw))))
        if not places:
            return "Executor: not connected. Open the game on the phone first."
        return (
            "Executor is connected in place "
            + ", ".join(places)
            + " - press Generate in that game's channel, or open the requested game on the phone."
        )

'''

anchor = "    async def status(self) -> str:"
assert src.count(anchor) == 1
src = src.replace(anchor, helper + anchor, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("connected-place hint added")
