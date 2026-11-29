import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import roblox
from config import Config, load_env
from pipeline import Pipeline


class _LLM:
    last_provider = "probe"


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    pipe = Pipeline(Config.from_env(), llm=_LLM())
    ref = roblox.GameRef(
        place_id=109576450376407, universe_id=10772543706, name="Sweep The Moon"
    )
    async with pipe._mcp() as mcp:
        await mcp.list_tools()
        warnings: list[str] = []
        selected = await pipe._select_client(mcp, ref, warnings)
        probe = await pipe._probe_place(mcp, ref)
    print("selected:", selected, "| warnings:", warnings)
    print("probe:", probe)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
