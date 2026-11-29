#!/usr/bin/env python3
"""Live loopback smoke test for ScriptBot. Run: python deploy/live_smoke.py

Spins a real MCP bridge (HTTP + JSON-RPC, loopback only), then exercises the
production code paths end to end against it, in one live process:

  1. MCP client handshake, tool discovery and calls
  2. production_readiness --live against the bridge
  3. pipeline.generate() with a stub LLM: context gather -> generate ->
     execute in the "client" -> console/soak/hook/UI verification ->
     session supervisor checkpoints and usage ledger
  4. retry after a measured failure (the supervisor must stay retryable)
  5. store export + session bookkeeping on disk

No external network, no Discord connection, no Roblox client; the bridge is
loopback-only. Exit code 0 = everything passed.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="sb-live-"))

from aiohttp import web  # noqa: E402

import pipeline  # noqa: E402
import roblox  # noqa: E402
from config import Config  # noqa: E402
from mcp_client import MCPClient  # noqa: E402

PLACE = 114326934417838
JOB = "11111111-2222-4333-a444-555555555555"

SCRIPT = '''--// Snowy - Test Game
local url = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local Library = loadstring(game:HttpGet(url))()
local window = Library:Window({ Title = "Snowy Studios", Subtitle = "Test Game" })
window:Tab({ Name = "UI Settings" })
getgenv().SnowyStudiosUnload = function() Library:Unload() end
print("Snowy Test Game loaded")
'''

STATE = {"console": ["[Log] boot ok"], "guis": 0, "hook": False, "attempts": 0}

TOOLS = {
    "list-clients": ({}, "aaaabbbb-cccc | Delta @ Test Game (place=%d job=j)" % PLACE),
    "set-active-client": ({"clientId": {"type": "string"}}, "ok"),
    "get-ai-script-context": ({"goal": {"type": "string"}}, "brief: shop + remotes"),
    "get-game-info": ({}, "Game Test Game"),
    "get-player-state": ({}, "health 100"),
    "search-instances": ({"selector": {"type": "string"}}, "RemoteEvent X"),
    "get-console-output": ({"limit": {"type": "number"}}, None),
    "execute-file": ({"content": {"type": "string"}}, None),
    "get-data-by-code": ({"code": {"type": "string"}}, None),
}


def schema(props, required=None):
    out = {"type": "object", "properties": props}
    if required:
        out["required"] = required
    return out


class LiveBridge:
    def __init__(self) -> None:
        self.sessions: set[str] = set()
        self.web = web.Application()
        self.web.router.add_post("/mcp", self.handle)

    async def handle(self, request: web.Request) -> web.Response:
        import uuid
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
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "serverInfo": {"name": "live-smoke", "version": "1"}}},
                headers=headers)
        if method and method.startswith("notifications/"):
            return web.Response(status=202)
        if method == "ping":
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {}})
        if method == "tools/list":
            tools = [{"name": n, "description": n,
                      "inputSchema": schema(*self._sr(n))} for n in TOOLS]
            return web.json_response(
                {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools}})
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
             "error": {"code": -32601, "message": "unknown"}})

    def _sr(self, name):
        props, _ = TOOLS[name]
        required = (list(props.keys())
                    if name in ("set-active-client", "execute-file", "get-data-by-code")
                    else None)
        return props, required

    def _call(self, name, args):
        if name == "get-console-output":
            return "\n".join(STATE["console"])
        if name == "execute-file":
            content = args.get("content", "")
            if "SnowyStudiosUnload=nil" in content:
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
                return f"SB_LIVE_PLACE:{PLACE}:1"
            if "SB_SESSION_ID" in code:
                return f"SB_SESSION_ID:{PLACE}:1:{JOB}"
            if "SnowyStudiosUnload" in code:
                return ("SB_SNOWY_STATE:function" if STATE["hook"] else "SB_SNOWY_STATE:nil")
            if "gethui" in code:
                STATE["guis"] += 1
                return ("Topbar,MainGUI,SnowyHub" if STATE["guis"] >= 2 else "Topbar,MainGUI")
            if "game.PlaceId" in code and "game.GameId" in code:
                return f"{PLACE},1"
            return "nil"
        return TOOLS[name][1]


class StubLLM:
    """Two scripted replies: a broken candidate, then the fixed one."""
    name = "stub"
    last_provider = "stub"
    last_model_actual = "stub-model"

    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, messages, model=None, max_tokens=8192, on_token=None):
        self.calls += 1
        if self.calls == 1:
            return "```lua\n-- BROKEN\n" + SCRIPT + "\n```"
        return "Fixed, here is the full file.\n```lua\n" + SCRIPT + "\n```"


async def stage(msg: str) -> None:
    print("  [stage]", msg)


async def main() -> int:
    bridge = LiveBridge()
    runner = web.AppRunner(bridge.web)
    await runner.setup()
    port = 16399
    site = web.TCPSite(runner, "127.0.0.1", port)
    await site.start()
    url = f"http://127.0.0.1:{port}/mcp"
    failures = 0

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {label}" + (f" ({detail})" if detail else ""))
        if not ok:
            failures += 1

    print("== 1. live MCP handshake over HTTP ==")
    try:
        async with MCPClient(url, timeout=15) as mcp:
            tools = await mcp.list_tools()
            check("bridge tool discovery", "get-data-by-code" in tools, f"{len(tools)} tools")
            name = mcp.find_tool("get-data-by-code")
            text = await mcp.call_tool(name, {"code": 'return "SB_LIVE_PLACE:1:1"'})
            check("live tools/call round trip", "SB_LIVE_PLACE" in text)
            latency = await mcp.ping(timeout=5)
            check("live ping health check", 0.0 <= latency < 5.0,
                  f"{latency * 1000:.1f} ms round trip")
    except Exception as exc:
        check("bridge tool discovery", False, str(exc))

    print("== 2. production readiness --live ==")
    import production_readiness
    try:
        report = await production_readiness.probe_bridge(
            Config(mcp_url=url, request_timeout=15),
            target_place=PLACE, target_universe=1)
        check("readiness live bridge probe",
              report.get("identity") == "matched" and report.get("bridge_ready") is True,
              json.dumps({k: report.get(k) for k in (
                  "transport", "identity", "place_id", "universe_id", "bridge_ready")}))
    except Exception as exc:
        check("readiness live bridge probe", False, f"{type(exc).__name__}: {exc}")

    print("== 3. end-to-end pipeline.generate with live verification ==")
    async def fake_resolve(session, text):
        return roblox.GameRef(place_id=PLACE, universe_id=1, name="Test Game")

    roblox.resolve = fake_resolve
    cfg = Config(mcp_url=url, request_timeout=20, data_dir=os.environ["DATA_DIR"])
    llm = StubLLM()
    pipe = pipeline.Pipeline(cfg, llm=llm)
    pipe._STARTUP_SETTLE_SECONDS = 0
    pipe._SOAK_SECONDS = 0
    pipe._HOOK_GRACE_POLL_SECONDS = 0
    try:
        result = await pipe.generate("Test Game", "show a status", verify=True, max_attempts=3)
        check("generation verified", result.verified)
        check("used the fixed (2nd) candidate", llm.calls == 2 and "BROKEN" not in result.script,
              f"{llm.calls} model calls")
        print("  verification log:", json.dumps(result.verification[:6], indent=2)[:800])
    except Exception as exc:
        check("generation verified", False, f"{type(exc).__name__}: {exc}")

    print("== 4. session supervisor stayed retryable after the failed attempt ==")
    try:
        state = pipe.sessions.snapshot()
        check("supervisor healthy after successful retry", state["status"] == "healthy",
              f"status={state['status']}")
    except Exception as exc:
        check("supervisor healthy after successful retry", False, str(exc))

    print("== 5. usage ledger recorded the run ==")
    try:
        summary = pipe.usage.summary()
        check("run recorded in ledger", summary["runs"] >= 1,
              f"runs={summary['runs']}")
    except Exception as exc:
        check("run recorded in ledger", False, str(exc))

    await runner.cleanup()
    print("LIVE SMOKE:", "PASS" if failures == 0 else f"FAIL ({failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
