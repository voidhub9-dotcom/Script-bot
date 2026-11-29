import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aiohttp

from config import Config, load_env


async def main() -> int:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    cfg = Config.from_env()
    if not cfg.openrouter_key:
        print("no OPENROUTER_API_KEY in env")
        return 1
    payload = {
        "model": cfg.openrouter_model,
        "messages": [{"role": "user", "content": "Reply with the single word: ready"}],
        "max_tokens": 16,
    }
    headers = {
        "Authorization": f"Bearer {cfg.openrouter_key}",
        "Content-Type": "application/json",
        "X-Title": "ScriptBot",
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as http:
        async with http.post(
            "https://openrouter.ai/api/v1/chat/completions",
            json=payload,
            headers=headers,
        ) as resp:
            body = await resp.text()
            print("status:", resp.status)
            if resp.status != 200:
                print("error body:", body[:400])
                return 1
            import json

            data = json.loads(body)
            choice = (data.get("choices") or [{}])[0]
            text = ((choice.get("message") or {}).get("content") or "").strip()
            print("model:", data.get("model"))
            print("finish:", choice.get("finish_reason"))
            print("text:", text[:60])
    return 0


if __name__ == "__main__":
    raise SystemExit(__import__("asyncio").run(main()))
