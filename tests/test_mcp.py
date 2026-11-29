from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp_client import MCPClient  # noqa: E402

def _gdbc_reply(args):
    """Return a properly escaped serialized Lua string, as the real bridge does."""
    import json
    code = args.get("code", "")
    if "SB_LIVE_PLACE" in code:
        return "SB_LIVE_PLACE:114326934417838:1"
    if "SB_SESSION_ID" in code:
        return "SB_SESSION_ID:114326934417838:1:11111111-2222-4333-a444-555555555555"
    if "SB_SNOWY_STATE" in code:
        return "SB_SNOWY_STATE:nil"
    if "tostring(game.PlaceId)" in code and "game.GameId" in code:
        value = "114326934417838,1"
        return "{" + json.dumps(value) + ",n=1}"
    if "SBSpyRead" in code or "SBSpy" in code:
        value = json.dumps({"remote":"BuyEgg", "method":"FireServer", "args":[100]}, separators=(",", ":"))
        return "{" + json.dumps(value) + ",n=1}"
    if "getscriptbytecode" in code:
        return '{"Players.Tester.PlayerGui.Shop.BuyScript|BuyEgg",n=1}'
    if "decompile" in code:
        return "{" + ",".join(json.dumps(line) for line in (
            '  local rs=game:GetService("ReplicatedStorage")',
            '> BuyEgg:FireServer(100, selected)', '---')) + ",n=3}"
    return '{"ok",n=1}'


TOOLS = {
    "list-clients": {
        "description": "list connected clients",
        "inputSchema": {"type": "object", "properties": {}},
        "reply": "aaaabbbb-cccc | Delta @ Test Game (place=114326934417838 job=test)",
    },
    "set-active-client": {
        "description": "select connected client",
        "inputSchema": {"type": "object", "properties": {"clientId": {"type": "string"}}},
        "reply": "ok",
    },
    "get-game-info": {
        "description": "game info",
        "inputSchema": {"type": "object", "properties": {}},
        "reply": "Break and Steal an Egg | services: ReplicatedStorage, Workspace",
    },
    "get-player-state": {
        "description": "player state",
        "inputSchema": {"type": "object", "properties": {}},
        "reply": "health=100 money=12345 position=(1,2,3)",
    },
    "find-game-systems": {
        "description": "game systems",
        "inputSchema": {"type": "object", "properties": {}},
        "reply": "ShopSystem remote=ReplicatedStorage.Remotes.BuyEgg",
    },
    "search-instances": {
        "description": "search instances",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        "reply": "RemoteEvent: ReplicatedStorage.Remotes.BuyEgg",
    },
    "execute": {
        "description": "execute lua",
        "inputSchema": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
        "reply": "script executed",
    },
    "script-grep": {
        "description": "grep scripts",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "literal": {"type": "boolean"},
                "contextLines": {"type": "number"},
                "limit": {"type": "number"},
                "maxMatchesPerScript": {"type": "number"},
                "maxResults": {"type": "number"},
            },
            "required": ["query"],
        },
        "reply": "ERROR: No script sources have been received from the Roblox client yet.",
    },
    "get-data-by-code": {
        "description": "run code and return data",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "timeout": {"type": "number"},
                "maxOutputChars": {"type": "number"},
            },
            "required": ["code"],
        },
        "reply": _gdbc_reply,
    },
}


class MockBridge:
    def __init__(self) -> None:
        self.sessions: set[str] = set()
        self.web = web.Application()
        self.web.router.add_post("/mcp", self.handle)

    async def handle(self, request: web.Request) -> web.Response:
        payload = await request.json()
        sid = request.headers.get("Mcp-Session-Id")
        if sid is not None and sid not in self.sessions:
            return web.json_response({"error": "session gone"}, status=404)
        method = payload.get("method")
        msg_id = payload.get("id")
        headers: dict[str, str] = {}
        if method == "initialize":
            new_sid = uuid.uuid4().hex
            self.sessions.add(new_sid)
            headers["Mcp-Session-Id"] = new_sid
            result = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mock-bridge", "version": "1.0"},
            }
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": result}, headers=headers
            )
        if method and method.startswith("notifications/"):
            return web.Response(status=202)
        if method == "tools/list":
            tools = [
                {
                    "name": name,
                    "description": spec["description"],
                    "inputSchema": spec["inputSchema"],
                }
                for name, spec in TOOLS.items()
            ]
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools}}
            )
        if method == "tools/call":
            params = payload.get("params") or {}
            name = params.get("name")
            spec = TOOLS.get(name)
            if not spec:
                return web.json_response(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32602, "message": f"unknown tool {name}"},
                    }
                )
            required = spec["inputSchema"].get("required") or []
            args = params.get("arguments") or {}
            missing = [r for r in required if r not in args]
            if missing:
                return web.json_response(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {
                            "isError": True,
                            "content": [{"type": "text", "text": f"missing {missing}"}],
                        },
                    }
                )
            return web.json_response(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": spec["reply"](args)
                                      if callable(spec["reply"]) else spec["reply"]}]
                    },
                }
            )
        return web.json_response(
            {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"unknown method {method}"},
            }
        )


async def run() -> int:
    bridge = MockBridge()
    runner = web.AppRunner(bridge.web)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 16385)
    await site.start()
    failures = 0
    try:
        async with MCPClient("http://127.0.0.1:16385/mcp", timeout=15) as mcp:
            tools = await mcp.list_tools()
            print("tools:", tools)
            assert "get-game-info" in tools, "tool list missing"

            name = mcp.find_tool("get-game-info")
            assert name == "get-game-info"
            text = await mcp.call_tool(name, {})
            print("game-info:", text)
            assert "Break and Steal" in text

            search = mcp.find_tool("search-instances")
            key = mcp.arg_key(search, "query", "selector")
            assert key == "query", key
            text = await mcp.call_tool(search, {key: "RemoteEvent"})
            print("search:", text)
            assert "BuyEgg" in text

            ex = mcp.find_tool("execute")
            exkey = mcp.arg_key(ex, "code", "source")
            assert exkey == "code"
            print("execute:", await mcp.call_tool(ex, {exkey: "print(1)"}))

        import pipeline
        from config import Config

        cfg = Config(mcp_url="http://127.0.0.1:16385/mcp", request_timeout=15)
        pipe = pipeline.Pipeline(cfg)
        import roblox

        ref = roblox.GameRef(place_id=114326934417838, universe_id=1, name="Test Game")
        warnings: list[str] = []
        ctx, client = await pipe._gather(ref, "auto farm", warnings)
        print("context head:", ctx[:200].replace("\n", " | "))
        assert "### game-info" in ctx
        assert "BuyEgg" in ctx
        assert "### remote-call-sites" in ctx, "call-site evidence missing"
        assert "BuyEgg:FireServer" in ctx, "call-site grep content missing"
        assert "### observed-remote-calls" in ctx, "observed calls missing"
        assert '"method":"FireServer"' in ctx, "observed args missing"
        print("pipeline context ok; warnings:", warnings)

        # A different game: distinct universe, otherwise the pipeline would
        # legitimately adopt the live client as a same-universe sibling place.
        ref2 = roblox.GameRef(place_id=999999, universe_id=777, name="Nope")
        w2: list[str] = []
        stages: list[str] = []

        async def _collect(message: str) -> None:
            stages.append(message)

        ctx2, client2 = await pipe._gather(
            ref2, "auto farm", w2, on_stage=_collect, wait_for_client=False
        )
        assert client2 == ""
        assert any("no executor" in w for w in w2), w2
        print("wait-gate ok; stages:", len(stages))
    except Exception as exc:
        failures += 1
        print("FAILED:", type(exc).__name__, exc)
    finally:
        await runner.cleanup()
    print("RESULT:", "PASS" if not failures else "FAIL")
    return failures


def test_mcp_integration() -> None:
    """Pytest entry point; also runnable via `python test_mcp.py`."""
    assert asyncio.run(run()) == 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
