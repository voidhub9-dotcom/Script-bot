"""Transport fallback: aiohttp failure must not disable Roblox lookups."""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp  # noqa: E402
import roblox  # noqa: E402


class _Boom:
    """A session whose request fails the way aiohttp does on this host."""

    def get(self, *args, **kwargs):
        raise aiohttp.ClientError("connection never completes")


class _JsonResponse:
    status = 200

    def __init__(self, payload):
        self._payload = payload

    async def json(self, content_type=None):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _Session:
    def __init__(self, payload=None):
        self.calls = 0
        self._payload = payload

    def get(self, *args, **kwargs):
        self.calls += 1
        return _JsonResponse(self._payload)


class _StatusOnly:
    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _StatusSession:
    def __init__(self, status):
        self.status = status

    def get(self, *args, **kwargs):
        return _StatusOnly(self.status)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        roblox._HTTP_FALLBACK_UNTIL = 0.0

    def tearDown(self):
        roblox._HTTP_FALLBACK_UNTIL = 0.0

    async def test_falls_back_when_aiohttp_never_answers(self):
        with mock.patch.object(roblox, "_get_json_urllib",
                               return_value={"universeId": 7}) as fallback:
            result = await roblox._get_json(_Boom(), "https://example.invalid/x")
        self.assertEqual(result, {"universeId": 7})
        fallback.assert_called_once()
        # A failure starts the cooldown so later lookups skip the stall.
        self.assertGreater(roblox._HTTP_FALLBACK_UNTIL, time.monotonic())

    async def test_aiohttp_success_does_not_use_fallback(self):
        with mock.patch.object(roblox, "_get_json_urllib") as fallback:
            result = await roblox._get_json(_Session({"universeId": 42}),
                                            "https://example.invalid/x")
        self.assertEqual(result, {"universeId": 42})
        fallback.assert_not_called()

    async def test_cooldown_skips_aiohttp_entirely(self):
        roblox._HTTP_FALLBACK_UNTIL = time.monotonic() + 60
        session = _Session({"ok": 1})
        with mock.patch.object(roblox, "_get_json_urllib",
                               return_value={"ok": 1}) as fallback:
            result = await roblox._get_json(session, "https://example.invalid/x")
        self.assertEqual(result, {"ok": 1})
        self.assertEqual(session.calls, 0)
        fallback.assert_called_once()

    async def test_real_http_error_is_not_retried_elsewhere(self):
        with mock.patch.object(roblox, "_get_json_urllib") as fallback:
            result = await roblox._get_json(_StatusSession(404),
                                            "https://example.invalid/x")
        self.assertIsNone(result)
        fallback.assert_not_called()

    def test_fallback_preserves_query_parameters(self):
        seen = {}

        class _Raw:
            status = 200

            def read(self):
                return b'{"ok": true}'

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout=0):
            seen["url"] = request.full_url
            seen["timeout"] = timeout
            return _Raw()

        with mock.patch.object(roblox.urllib.request, "urlopen", fake_urlopen):
            result = roblox._get_json_urllib("https://example.invalid/x?z=9", 5,
                                             {"a": ["1", "2"]})
        self.assertEqual(result, {"ok": True})
        self.assertIn("z=9", seen["url"])
        self.assertIn("a=1&a=2", seen["url"])
        self.assertEqual(seen["timeout"], 5)


if __name__ == "__main__":
    unittest.main()
