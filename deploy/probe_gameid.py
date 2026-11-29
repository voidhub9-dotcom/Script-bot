PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

start = src.find("    async def _probe_place(self, mcp: MCPClient, ref: roblox.GameRef) -> bool | None:")
end = src.find("    async def _select_client(", start)
assert start != -1 and end != -1 and start < end

new = '''    async def _probe_place(self, mcp: MCPClient, ref: roblox.GameRef) -> bool | None:
        """True when the client is in the requested game.

        `game.GameId` is the universe id, which stays the same even when a game
        runs a different place id than the one that was selected (start place
        vs server place). Trusting only PlaceId breaks those games, and the
        Roblox web API is often unreachable from this host.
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
        if text.startswith("ERROR:"):
            return None

        numbers = []
        for token in re.findall(r"\\b(?:\\d+(?:\\.\\d+)?[eE][+-]?\\d+|\\d+)\\b", text):
            try:
                numbers.append(int(float(token)))
            except (ValueError, OverflowError):
                continue
        if not numbers:
            return None

        place = numbers[0]
        universe = numbers[1] if len(numbers) > 1 else None
        if place == ref.place_id:
            return True
        if ref.universe_id and universe is not None and universe == int(ref.universe_id):
            return True
        if ref.universe_id and universe is None:
            # Older connectors answer with PlaceId only; fall back to the API.
            guessed = await self._place_universe(place)
            if guessed is not None and int(guessed) == int(ref.universe_id):
                return True
        return False

'''

src = src[:start] + new + src[end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("probe compares GameId (universe) instead of only PlaceId")
