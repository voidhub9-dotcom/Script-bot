PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''        for token in re.findall(r"\\b(?:\\d+(?:\\.\\d+)?[eE][+-]?\\d+|\\d+)\\b", text):
            try:
                if int(float(token)) == ref.place_id:
                    return True
            except (ValueError, OverflowError):
                continue
        return False'''

new = '''        observed = None
        for token in re.findall(r"\\b(?:\\d+(?:\\.\\d+)?[eE][+-]?\\d+|\\d+)\\b", text):
            try:
                observed = int(float(token))
            except (ValueError, OverflowError):
                continue
            if observed == ref.place_id:
                return True
        if observed is None:
            return None

        # A universe can map several place IDs into one game (start place vs
        # the place a server actually runs). Accept that, or every run fails on
        # a technicality.
        if not ref.universe_id:
            return False
        from_universe = await self._place_universe(observed)
        if from_universe is None:
            return False
        return int(from_universe) == int(ref.universe_id)

    async def _place_universe(self, place_id: int) -> int | None:
        """Universe for a place id, via Roblox or its mirror, cached."""
        cache = getattr(self, "_universe_cache", None)
        if cache is None:
            cache = {}
            self._universe_cache = cache
        if place_id in cache:
            return cache[place_id]
        value = None
        for host in ("https://apis.roblox.com", "https://apis.roproxy.com"):
            try:
                async with aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=8)
                ) as http:
                    async with http.get(
                        f"{host}/universes/v1/places/{place_id}/universe"
                    ) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json(content_type=None)
                if isinstance(data, dict) and isinstance(data.get("universeId"), int):
                    value = data["universeId"]
                    break
            except Exception:
                continue
        cache[place_id] = value
        return value'''

assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("place probe now accepts same-universe place ids")
