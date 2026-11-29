from __future__ import annotations

import asyncio
import sys
from dataclasses import replace
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import roblox  # noqa: E402
from config import Config  # noqa: E402
from mcp_client import MCPClient  # noqa: E402
from pipeline import Pipeline, VerificationFailed  # noqa: E402


class FakeLLM:
    def __init__(self, scripts: list[str]) -> None:
        self.scripts = scripts
        self.calls = 0
        self.last_provider = "fake"
        self.last_model_actual = ""

    async def chat(self, messages, model=None, max_tokens=8192, on_token=None):
        text = self.scripts[min(self.calls, len(self.scripts) - 1)]
        self.calls += 1
        if on_token is not None:
            on_token(text[:60])
        return text


STATE = {"console": ["[Log] boot ok", "[Log] welcome"], "guis": 0, "hook": False}

SCRIPT = '''--// Snowy - Test Game
local url = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local Library = loadstring(game:HttpGet(url))()
local window = Library:Window({ Title = "Snowy Studios", Subtitle = "Test Game" })
window:Tab({ Name = "UI Settings" })
getgenv().SnowyStudiosUnload = function() Library:Unload() end
print("Snowy Test Game loaded")
'''


def schema(props: dict, required: list | None = None) -> dict:
    out: dict = {"type": "object", "properties": props}
    if required:
        out["required"] = required
    return out


TOOLS = {
    "list-clients": ({}, "aaaabbbb-cccc | T @ Old Game (place=111 job=j)\nccccdddd-eeee | T @ Test Game (place=114326934417838 job=k)"),
    "set-active-client": ({"clientId": {"type": "string"}}, "ok"),
    "get-ai-script-context": ({"goal": {"type": "string"}}, "brief: shop + remotes"),
    "get-game-info": ({}, "Game Test Game"),
    "get-player-state": ({}, "health 100"),
    "search-instances": ({"selector": {"type": "string"}}, "RemoteEvent X"),
    "get-console-output": ({"limit": {"type": "number"}}, None),
    "execute-file": ({"content": {"type": "string"}}, None),
    "get-data-by-code": ({"code": {"type": "string"}}, None),
}


class MockBridge:
    def __init__(self) -> None:
        self.sessions: set[str] = set()
        self.web = web.Application()
        self.web.router.add_post("/mcp", self.handle)

    async def handle(self, request: web.Request) -> web.Response:
        import uuid

        payload = await request.json()
        sid = request.headers.get("Mcp-Session-Id")
        if sid is not None and sid not in self.sessions:
            return web.json_response({"error": "gone"}, status=404)
        method = payload.get("method")
        msg_id = payload.get("id")
        headers: dict[str, str] = {}
        if method == "initialize":
            new_sid = uuid.uuid4().hex
            self.sessions.add(new_sid)
            headers["Mcp-Session-Id"] = new_sid
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "mock", "version": "1"}}},
                headers=headers,
            )
        if method and method.startswith("notifications/"):
            return web.Response(status=202)
        if method == "tools/list":
            tools = [
                {"name": n, "description": n, "inputSchema": schema(*self._sr(n))}
                for n in TOOLS
            ]
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools}}
            )
        if method == "tools/call":
            params = payload.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            text = self._call(name, args)
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id,
                 "result": {"content": [{"type": "text", "text": text}]}})
        return web.json_response(
            {"jsonrpc": "2.0", "id": msg_id,
             "error": {"code": -32601, "message": "nope"}})

    def _sr(self, name: str):
        props, _ = TOOLS[name]
        required = None
        if name in ("set-active-client", "execute-file", "get-data-by-code"):
            required = list(props.keys())
        return props, required

    def _call(self, name: str, args: dict) -> str:
        if name == "get-console-output":
            return "\n".join(STATE["console"])
        if name == "execute-file":
            content = args.get("content", "")
            if "e.SnowyStudiosUnload=nil" in content:
                STATE["hook"] = False
                STATE["guis"] = 0
                return "ok"
            STATE["hook"] = "SnowyStudiosUnload" in content
            if "BROKEN" in content:
                STATE["console"].append("Players.T.PlayerScripts:12: attempt to index nil with 'X'")
                STATE["console"].append("Stack Begin")
                STATE["console"].append("Stack End")
            else:
                STATE["console"].append("Test Game loaded")
            return "ok"
        if name == "get-data-by-code":
            code = args.get("code", "")
            if "SB_LIVE_PLACE" in code:
                return "SB_LIVE_PLACE:114326934417838:1"
            if "SB_SESSION_ID" in code:
                return "SB_SESSION_ID:114326934417838:1:11111111-2222-4333-a444-555555555555"
            if "type(getgenv().SnowyStudiosUnload)" in code:
                return "SB_SNOWY_STATE:function" if STATE["hook"] else "SB_SNOWY_STATE:nil"
            if "game.PlaceId" in code and "game.GameId" in code:
                return "114326934417838,1"
            if "gethui" in code:
                STATE["guis"] += 1
                if STATE["guis"] >= 2:
                    return "Topbar,MainGUI,SnowyHub"
                return "Topbar,MainGUI"
            if "PlaceId" in code:
                return "114326934417838"
            return "nil"
        return TOOLS[name][1]


async def fake_resolve(session, text: str):
    return roblox.GameRef(place_id=114326934417838, universe_id=1, name="Test Game")


async def scenario_fix_then_pass() -> None:
    roblox.resolve = fake_resolve  # type: ignore[method-assign]
    cfg = Config(mcp_url="http://127.0.0.1:16387/mcp", request_timeout=20)
    llm = FakeLLM([
        "```lua\n-- BROKEN\n" + SCRIPT + "\n```",
        "Fixed, here is the full file.\n```lua\n" + SCRIPT + "\n```",
    ])
    pipe = Pipeline(cfg, llm=llm)
    pipe._STARTUP_SETTLE_SECONDS = 0
    pipe._SOAK_SECONDS = 0
    pipe._HOOK_GRACE_POLL_SECONDS = 0
    result = await pipe.generate("Test Game", "show a status", verify=True, max_attempts=3)
    assert result.verified, result.verification
    assert result.attempts == 2, result.attempts
    assert "BROKEN" not in result.script
    assert llm.calls == 2, llm.calls
    assert "Fixed" in result.reasoning, repr(result.reasoning)
    print("fix-then-pass: ok", result.verification)

    from pipeline import BusyRun

    pipe._claim("gen:114326934417838")
    try:
        await pipe.generate("Test Game", "show a status", verify=True, max_attempts=1)
        raise AssertionError("expected BusyRun")
    except BusyRun:
        print("busy-run raises: ok")
    finally:
        pipe._release("gen:114326934417838")


async def scenario_always_broken() -> None:
    STATE["console"] = ["[Log] boot ok"]
    STATE["guis"] = 0
    roblox.resolve = fake_resolve  # type: ignore[method-assign]
    # With the toolkit fallback enabled the bot delivers the universal toolkit
    # instead of raising (see UNIVERSAL_TOOLKIT_RELEASE.md); disable it here so
    # this scenario keeps exercising the documented raise-as-before path.
    cfg = replace(Config(mcp_url="http://127.0.0.1:16387/mcp", request_timeout=20),
                  universal_toolkit=False)
    llm = FakeLLM(["```lua\n-- BROKEN\n" + SCRIPT + "\n```"])
    pipe = Pipeline(cfg, llm=llm)
    pipe._STARTUP_SETTLE_SECONDS = 0
    pipe._SOAK_SECONDS = 0
    pipe._HOOK_GRACE_POLL_SECONDS = 0
    try:
        await pipe.generate("Test Game", "x", verify=True, max_attempts=2)
    except VerificationFailed as exc:
        assert len(exc.log) > 0
        assert llm.calls == 2, llm.calls
        print("always-broken raises: ok")
        return
    raise AssertionError("expected VerificationFailed")


async def scenario_on_stage() -> None:
    roblox.resolve = fake_resolve  # type: ignore[method-assign]
    cfg = Config(mcp_url="http://127.0.0.1:16387/mcp", request_timeout=20)
    llm = FakeLLM(["```lua\n" + SCRIPT + "\n```"])
    pipe = Pipeline(cfg, llm=llm)
    pipe._STARTUP_SETTLE_SECONDS = 0
    pipe._SOAK_SECONDS = 0
    pipe._HOOK_GRACE_POLL_SECONDS = 0
    stages: list[str] = []

    async def _collect(message: str) -> None:
        stages.append(message)

    result = await pipe.generate("Test Game", "show a status", verify=True, max_attempts=1, on_stage=_collect)
    assert result.verified, result.verification
    joined = " ".join(stages)
    for marker in ("Resolving", "Gathering", "Generating", "verifying"):
        assert marker in joined, (marker, stages)
    print("on-stage emits: ok", len(stages))


async def main() -> int:
    bridge = MockBridge()
    runner = web.AppRunner(bridge.web)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 16387)
    await site.start()
    failures = 0
    try:
        async with MCPClient("http://127.0.0.1:16387/mcp", timeout=15) as mcp:
            assert "execute-file" in await mcp.list_tools()
        await scenario_fix_then_pass()
        await scenario_always_broken()
        await scenario_on_stage()
    except Exception as exc:
        failures += 1
        print("FAILED:", type(exc).__name__, exc)
    finally:
        await runner.cleanup()
    print("RESULT:", "PASS" if not failures else "FAIL")
    return failures


def test_verify_integration() -> None:
    """Pytest entry point; also runnable via `python test_verify.py`."""
    assert asyncio.run(main()) == 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
