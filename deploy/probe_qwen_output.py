import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp

from config import Config, load_env
from llm import SYSTEM_PROMPT, extract_lua, extract_lua_info


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    cfg = Config.from_env()
    payload = {
        "model": cfg.openrouter_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Game: Bid For An Egg! (placeId 85834455114754)\n"
                    "Request: teleport to the bidding tables.\n"
                    "Return the complete Snowy Luau file."
                ),
            },
        ],
        "max_tokens": 2000,
    }
    headers = {
        "Authorization": f"Bearer {cfg.openrouter_key}",
        "Content-Type": "application/json",
        "X-Title": "ScriptBot",
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as http:
        async with http.post(
            "https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers
        ) as resp:
            body = await resp.text()
            print("status:", resp.status)
            if resp.status != 200:
                print(body[:400])
                return 1
            data = json.loads(body)
            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            content = msg.get("content") or ""
            reasoning = msg.get("reasoning") or ""
            print("finish:", choice.get("finish_reason"))
            print("content chars:", len(content), "reasoning chars:", len(reasoning))
            script, truncated = extract_lua_info(content)
            print("extract_lua chars:", len(script), "truncated:", truncated)
            print("head:", repr(content[:200]))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
