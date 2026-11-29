"""Check an OpenRouter key and selected model without printing secrets or purchasing tokens.

Run with the ScriptBot virtualenv after setting OPENROUTER_API_KEY in .env.
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config, load_env
from llm import LLMClient, LLMError


async def main():
    root = Path(__file__).resolve().parents[1]
    load_env(root / '.env')
    cfg = Config.from_env()
    if not cfg.openrouter_key:
        print('FAIL: OPENROUTER_API_KEY missing in .env')
        return 1
    client = LLMClient(cfg.openrouter_key, cfg.openrouter_model, cfg.openrouter_url, timeout=30, name='openrouter')
    try:
        models = await client.list_models()
    except LLMError as exc:
        print('FAIL: OpenRouter API authentication or model listing failed:', str(exc)[:200])
        return 1
    found = any(m.get('id') == cfg.openrouter_model for m in models)
    print('API authentication: OK')
    print('Selected model:', cfg.openrouter_model)
    print('Model in API catalog:', 'YES' if found else 'NO (check model name)')
    print('No generation request was made; live generation not yet verified.')
    return 0 if found else 1

if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
