"""Tests for the hardened MCP client (mcp_client.py upgrade)."""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp_client import MCPClient, MCPError, MCPRateLimited  # noqa: E402


def _app(handle):
    app = web.Application()
    app.router.add_post("/mcp", handle)
    return app


async def _serve(handle):
    runner = web.AppRunner(_app(handle))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    return runner, f"http://127.0.0.1:{port}/mcp"


def _reply(msg_id, result=None, error=None, headers=None):
    body = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        body["error"] = error
    else:
        body["result"] = result
    return web.json_response(body, headers=headers)


class PingTests:
    def test_all(self):
        async def handle(request):
            payload = await request.json()
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                return _reply(payload["id"], {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "t", "version": "1"}})
            if method == "ping":
                return _reply(payload["id"], {})
            return _reply(payload["id"], error={"code": -32601, "message": "?"})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    latency = await mcp.ping(timeout=5)
                    assert 0.0 <= latency < 5.0
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("ping ok")


class RateLimitTests:
    def test_all(self):
        calls = {"n": 0}

        async def handle(request):
            payload = await request.json()
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                return _reply(payload["id"], {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "t", "version": "1"}})
            calls["n"] += 1
            if calls["n"] <= 2:
                return web.json_response({"error": "slow down"}, status=429,
                                         headers={"Retry-After": "17"})
            return _reply(payload["id"], {})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    exc = None
                    try:
                        await mcp.call_tool("get-game-info", {})
                    except MCPRateLimited as caught:
                        exc = caught
                    assert exc is not None, "expected MCPRateLimited"
                    assert isinstance(exc, MCPError), "must subclass MCPError"
                    assert exc.retry_after == 17.0
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("rate-limit ok")


class StructuredContentTests:
    def test_all(self):
        async def handle(request):
            payload = await request.json()
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                return _reply(payload["id"], {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "t", "version": "1"}})
            return _reply(payload["id"], {
                "content": [],
                "structuredContent": {"place": 123, "universe": 4}})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    text = await mcp.call_tool("get-game-info", {})
                    assert '"place"' in text and "123" in text
                    raw = await mcp.call_tool_result("get-game-info", {})
                    assert raw.get("structuredContent") == {"place": 123, "universe": 4}
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("structured content ok")


class ProtocolNegotiationTests:
    def test_all(self):
        async def handle(request):
            payload = await request.json()
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                return _reply(payload["id"], {
                    "protocolVersion": "2025-03-26", "capabilities": {},
                    "serverInfo": {"name": "old", "version": "0.9"}})
            return _reply(payload["id"], {})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    assert mcp.negotiated_version == "2025-03-26"
                    assert mcp.protocol_version == "2025-06-18"
                    await mcp.call_tool("x", {})
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("protocol negotiation ok")


class SSEParsingTests:
    def test_all(self):
        # Multi-block stream with event/id/comment lines, CRLF and no final
        # blank line: only the JSON data blocks must be parsed.
        body = (
            ": keep-alive\r\n"
            "event: message\r\n"
            'data: {"jsonrpc":"2.0","id":7,"result":{"ok":true}}\r\n'
            "\r\n"
            "data: [DONE]\n"
            '\n: another comment\ndata: {"not":"for us","id":99}\n\n'
        )
        msgs = MCPClient._parse_sse(body)
        assert len(msgs) == 2, msgs
        assert msgs[0]["id"] == 7 and msgs[0]["result"] == {"ok": True}
        assert msgs[1] == {"not": "for us", "id": 99}
        print("sse parsing ok")


class CallTimeoutTests:
    def test_all(self):
        async def handle(request):
            payload = await request.json()
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                return _reply(payload["id"], {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "t", "version": "1"}})
            if payload.get("method") == "tools/list":
                return _reply(payload["id"], {"tools": [
                    {"name": "slow", "description": "d", "inputSchema": {"type": "object"}}]})
            await asyncio.sleep(2.5)  # exceeds the per-call timeout below
            return _reply(payload["id"], {})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    await mcp.list_tools()
                    started = asyncio.get_event_loop().time()
                    failed = False
                    try:
                        await mcp.call_tool("slow", {}, timeout=0.5)
                    except (MCPError, asyncio.TimeoutError):
                        failed = True
                    assert failed, "per-call timeout did not fire"
                    elapsed = asyncio.get_event_loop().time() - started
                    assert elapsed < 2.0, f"timeout took {elapsed:.2f}s"
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("per-call timeout ok")


class SessionGoneTests:
    def test_all(self):
        sessions: set[str] = set()

        async def handle(request):
            payload = await request.json()
            sid = request.headers.get("Mcp-Session-Id")
            method = payload.get("method")
            if method and method.startswith("notifications/"):
                return web.Response(status=202)
            if method == "initialize":
                new = uuid.uuid4().hex
                sessions.add(new)
                return _reply(payload["id"], {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "t", "version": "1"}},
                    headers={"Mcp-Session-Id": new})
            if sid not in sessions:
                return web.json_response({"error": "gone"}, status=404)
            return _reply(payload["id"], {})

        async def run():
            runner, url = await _serve(handle)
            try:
                async with MCPClient(url, timeout=15) as mcp:
                    # tools/call on an expired session must NOT be replayed.
                    sessions.clear()
                    mcp.session_id = "deadbeef"
                    exc = None
                    try:
                        await mcp.call_tool("x", {})
                    except MCPError as caught:
                        exc = caught
                    assert exc is not None and "not replayed" in str(exc), exc
            finally:
                await runner.cleanup()

        asyncio.run(run())
        print("session-gone semantics preserved")


def test_mcp_upgrade():
    PingTests().test_all()
    RateLimitTests().test_all()
    StructuredContentTests().test_all()
    ProtocolNegotiationTests().test_all()
    SSEParsingTests().test_all()
    CallTimeoutTests().test_all()
    SessionGoneTests().test_all()


if __name__ == "__main__":
    test_mcp_upgrade()
