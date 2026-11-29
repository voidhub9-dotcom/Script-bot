import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp

from config import Config, load_env
from pipeline import Pipeline
import roblox


class _LLM:
    last_provider = "probe"


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    pipe = Pipeline(Config.from_env(), llm=_LLM())
    for pid in (109576450376407, 109576450376410, 114326934417838):
        uid = await pipe._place_universe(pid)
        print(f"place {pid} -> universe {uid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
