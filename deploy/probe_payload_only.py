PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

start = src.find("    async def _probe_place(self, mcp: MCPClient, ref: roblox.GameRef) -> bool | None:")
end = src.find("    async def _place_universe(", start)
assert start != -1 and end != -1 and start < end

new = '''    async def _probe_place(self, mcp: MCPClient, ref: roblox.GameRef) -> bool | None:
        """True when the client is in the requested game.

        The bridge prints a `[client=... place=... job=<uuid>]` stamp before the
        JSON payload. Digits inside the job uuid would otherwise be parsed as
        the place id, and 14-digit place ids lose precision through float
        conversion - so only the payload line is read, as exact strings.
        """
        tool = mcp.find_tool("get-data-by-code", "data-by-code")
        if not tool:
            return None
        key = mcp.arg_key(tool, "code")
        if not key:
            return None
        code = 'return tostring(game.PlaceId)..","..tostring(game.GameId)'
        try:
            text = await mcp.call_tool(tool, {key: code})
        except (MCPError, asyncio.TimeoutError):
            return None
        if not text or text.startswith("ERROR:"):
            return None

        payload = text.strip().splitlines()[-1] if text.strip() else ""
        if payload.startswith("{"):
            payload = payload[1:]
            payload = re.sub(r',n=\\d+\\}$', "", payload)
            payload = payload.strip().strip('"')
        numbers = [int(tok) for tok in re.findall(r"\\d+", payload)]
        if not numbers:
            # Fall back to the raw probe: float-safe comparison only.
            for tok in re.findall(r"\\b(?:\\d+(?:\\.\\d+)?[eE][+-]?\\d+)\\b", text):
                try:
                    if int(float(tok)) == ref.place_id:
                        return True
                except (ValueError, OverflowError):
                    continue
            return None

        place = numbers[0]
        universe = numbers[1] if len(numbers) > 1 else None
        if place == ref.place_id:
            return True
        if ref.universe_id and universe is not None and universe == int(ref.universe_id):
            return True
        if ref.universe_id and universe is None:
            guessed = await self._place_universe(place)
            if guessed is not None and int(guessed) == int(ref.universe_id):
                return True
        return False

'''

src = src[:start] + new + src[end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("probe reads only the payload line")
