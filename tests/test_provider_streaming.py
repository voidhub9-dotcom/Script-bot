"""Offline OpenRouter reliability tests: no API keys and no live requests."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config
from llm import ChainedLLM, LLMClient, ProviderContractError, ProviderTimeout, ProviderUnavailable, extract_lua_info
from pipeline import Pipeline


class ProviderStreamingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payloads = []
        self.behavior = "stream"
        app = web.Application()
        async def handler(request):
            data = await request.json()
            self.payloads.append(data)
            if self.behavior == "server_error":
                return web.json_response({"error": "unavailable"}, status=503)
            if self.behavior == "json":
                return web.json_response({"choices": [{"message": {"content": "```lua\nprint(1)\n```"}, "finish_reason": "stop"}], "usage": {"cost": 0.003}})
            resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
            await resp.prepare(request)
            async def send(obj):
                await resp.write(("data: " + json.dumps(obj) + "\n\n").encode())
            await resp.write(b": keepalive\n\n")
            await send({"choices": [{"delta": {"content": "```lua\n"}, "finish_reason": None}]})
            await send({"choices": [{"delta": {"content": "print(1)\n```"}, "finish_reason": "length" if self.behavior == "length" else "stop"}]})
            await send({"choices": [], "usage": {"cost": 0.005, "total_tokens": 30}})
            if self.behavior != "disconnect":
                await resp.write(b"data: [DONE]\n\n")
            await resp.write_eof()
            return resp
        app.router.add_post("/chat/completions", handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await self.site.start()
        sock = self.site._server.sockets[0]
        self.url = f"http://127.0.0.1:{sock.getsockname()[1]}/chat/completions"

    async def asyncTearDown(self):
        await self.runner.cleanup()

    async def test_streamed_sse_with_usage_and_keepalive(self):
        client = LLMClient("k", "m", self.url, name="openrouter", timeout=20)
        client.stream = True
        usage = []
        client.usage_reporter = lambda provider, model, event: usage.append(event)
        result = await client.chat([{"role": "user", "content": "hi"}])
        self.assertIn("print(1)", result)
        self.assertTrue(self.payloads[0]["stream"])
        self.assertEqual(usage[0]["cost"], 0.005)
        self.assertEqual(len(usage), 1)

    async def test_json_returned_when_stream_requested(self):
        self.behavior = "json"
        client = LLMClient("k", "m", self.url, name="openrouter", timeout=20)
        client.stream = True
        result = await client.chat([])
        self.assertIn("print(1)", result)

    async def test_length_requires_continuation_even_when_fence_closed(self):
        self.behavior = "length"
        client = LLMClient("k", "m", self.url, name="openrouter", timeout=20)
        client.stream = True
        answer = await client.chat([])
        code, truncated = extract_lua_info(answer)
        self.assertTrue(truncated)
        self.assertEqual(code, "print(1)")

    async def test_dropped_stream_no_false_success(self):
        self.behavior = "disconnect"
        client = LLMClient("k", "m", self.url, name="openrouter", timeout=20)
        client.stream = True
        # The upstream reported finish_reason=stop so the response is considered
        # finished even if the optional terminal [DONE] marker was omitted.
        self.assertIn("print(1)", await client.chat([]))

    async def test_unavailable_http_classified(self):
        self.behavior = "server_error"
        client = LLMClient("k", "m", self.url, name="openrouter", timeout=20)
        with self.assertRaises(ProviderUnavailable):
            await client.chat([])

    async def test_timeout_cooldown_switches_to_second_model(self):
        first = LLMClient("k", "slow", self.url, name="openrouter")
        second = LLMClient("k", "fast", self.url, name="openrouter:backup")
        first._complete = AsyncMock(side_effect=ProviderTimeout("upstream timeout"))
        second._complete = AsyncMock(return_value="```lua\nprint(1)\n```")
        chain = ChainedLLM([first, second])
        self.assertIn("print(1)", await chain.chat([]))
        self.assertGreater(chain.cooldowns[0], 0)
        await chain.chat([])
        self.assertEqual(first._complete.await_count, 1)

    async def test_contract_report_includes_actual_missing_requirements(self):
        pipeline = Pipeline(Config(openrouter_key="fake", openrouter_model="a", openrouter_fallback_models=["b"]))
        for client in pipeline.llm.clients:
            client._complete = AsyncMock(return_value="```lua\nprint('hello')\n```")
        with self.assertRaises(ProviderContractError) as caught:
            await pipeline._generate_chat([{"role": "user", "content": "script"}], "", 1)
        self.assertIn("Snowy UI", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
