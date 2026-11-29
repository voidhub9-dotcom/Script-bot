import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import roblox
from config import Config, load_env
from pipeline import Pipeline


class _LLM:
    last_provider = "probe"
    last_model_actual = ""


CHEAP = """-- probe
local ok = pcall(function() return game.PlaceId end)
print("probe ok", ok)
"""


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    config = Config.from_env()
    pipe = Pipeline(config, llm=_LLM())
    ref = roblox.GameRef(place_id=85834455114754, universe_id=None, name="probe place")
    warnings: list[str] = []
    ok, detail = await pipe._verify(CHEAP, ref, warnings)
    print("VERIFY:", ok)
    for line in detail:
        print(" -", line[:200])
    print("warnings:", warnings)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
