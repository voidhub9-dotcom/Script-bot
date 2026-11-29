import unittest
from unittest.mock import AsyncMock
from config import Config
from pipeline import Pipeline
from llm import LLMClient, ProviderRateLimited

class CooldownTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_model_prevents_immediate_requery(self):
        client = LLMClient('key','qwen/qwen3-coder-next','https://openrouter.ai/api/v1/chat/completions')
        client.chat = AsyncMock(side_effect=ProviderRateLimited('upstream 429', 90))
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            pipe = Pipeline(Config(data_dir=directory), llm=client)
            with self.assertRaises(ProviderRateLimited):
                await pipe._generate_chat([{'role':'user','content':'hello'}], '', 1)
            with self.assertRaises(ProviderRateLimited) as exc:
                await pipe._generate_chat([{'role':'user','content':'hello'}], '', 1)
            self.assertIn('cooling down', str(exc.exception))
            self.assertEqual(client.chat.await_count, 1)

    async def test_single_model_quality_router_cooldown(self):
        client = LLMClient('key','qwen/qwen3-coder-next','https://openrouter.ai/api/v1/chat/completions')
        client.chat = AsyncMock(side_effect=ProviderRateLimited('upstream 429', 90))
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            pipe = Pipeline(Config(data_dir=directory, quality_router_enabled=True), llm=client)
            with self.assertRaises(ProviderRateLimited):
                await pipe._generate_chat([{'role':'user','content':'hello'}], '', 1)
            with self.assertRaises(ProviderRateLimited):
                await pipe._generate_chat([{'role':'user','content':'hello'}], '', 1)
            self.assertEqual(client.chat.await_count, 1)

if __name__ == '__main__':
    unittest.main()
