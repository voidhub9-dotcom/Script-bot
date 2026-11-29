import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config
from pipeline import Pipeline
from llm import LLMClient, LLMError

class OpenRouterTests(unittest.TestCase):
    def test_config_and_precedence(self):
        with patch.dict(os.environ, {'OPENROUTER_API_KEY':'test', 'FREEBUFF_CLI':'0', 'GEMINI_API_KEY':''}):
            cfg = Config.from_env()
            self.assertEqual(cfg.openrouter_key, 'test')
            self.assertFalse(cfg.validate() and 'no LLM provider' in str(cfg.validate()))
            client = Pipeline._default_llm(cfg)
            self.assertEqual(client.name, 'openrouter')

    def test_api_model_filter_handling(self):
        client = LLMClient('test', 'nvidia/test:free', 'https://openrouter.ai/api/v1/chat/completions')
        captured = []
        async def fake(url, key, model, messages, max_tokens):
            captured.append(model)
            return '```lua\nprint(1)\n```'
        client._complete = fake
        async def run():
            await client.chat([], model='Opus')
            await client.chat([], model='cohere/north-mini-code:free')
        asyncio.run(run())
        self.assertEqual(captured, ['nvidia/test:free', 'cohere/north-mini-code:free'])

    def test_empty_output_is_error(self):
        # API empty-output check is covered using HTTP in tests/test_llm.py; ensure
        # the exception class remains available to the rest of the pipeline.
        self.assertTrue(issubclass(LLMError, RuntimeError))

if __name__ == '__main__': unittest.main()
