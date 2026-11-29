from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import roblox  # noqa: E402
from config import Config  # noqa: E402
from pipeline import Pipeline  # noqa: E402


def _pipe() -> Pipeline:
    return Pipeline(Config(), llm=object())


class _RecoveryBridge:
    """Fake MCP bridge for baseline-recovery scenarios."""

    def __init__(self, hook_after_force: bool, hook_after_rejoin: bool) -> None:
        self.hook_after_force = hook_after_force
        self.hook_after_rejoin = hook_after_rejoin
        self.hook_live = True
        self.executed: list[str] = []
        self.clients = "aaaa1111-bbbb | T @ Test Game (place=100 job=j)"

    def find_tool(self, *names):
        return names[0] if names else None

    def arg_key(self, tool, *names):
        return names[0] if names else None

    async def call_tool(self, name, arguments=None):
        code = (arguments or {}).get("code", "")
        self.executed.append(code)
        if name == "list-clients":
            return self.clients
        if name == "set-active-client":
            return "ok"
        if name == "get-data-by-code":
            if "SnowyStudiosUnload" in code:
                return "SB_SNOWY_STATE:function" if self.hook_live else "SB_SNOWY_STATE:nil"
            return "100"
        if name in ("execute", "execute-file"):
            if "TeleportService" in code:
                self.hook_live = not self.hook_after_rejoin
                return "SB_REJOIN:requested"
            if "SnowyStudiosUnload" in code:
                self.hook_live = not self.hook_after_force
                return "ok"
            return "ok"
        return "ok"


async def _force_clean_case() -> None:
    pipe = _pipe()
    ref = roblox.GameRef(place_id=100, name="Test Game")
    mcp = _RecoveryBridge(hook_after_force=True, hook_after_rejoin=False)
    ok = await pipe._recover_baseline(mcp, ref, log := [])
    assert ok, "force-unload recovery should succeed"
    assert any("force-unloaded" in line for line in log)
    assert not any("TeleportService" in code for code in mcp.executed), \
        "rejoin must not be requested when force-unload works"


def test_recover_baseline_force_unload() -> None:
    asyncio.run(_force_clean_case())


async def _rejoin_case() -> None:
    pipe = _pipe()
    ref = roblox.GameRef(place_id=100, name="Test Game")
    mcp = _RecoveryBridge(hook_after_force=False, hook_after_rejoin=True)
    ok = await pipe._recover_baseline(mcp, ref, log := [])
    assert ok, "rejoin recovery should succeed"
    assert any("rejoining" in line for line in log)
    assert any("TeleportService" in code for code in mcp.executed), \
        "rejoin must be requested when force-unload fails"


def test_recover_baseline_rejoin() -> None:
    asyncio.run(_rejoin_case())


async def _give_up_case() -> None:
    import pipeline as pipeline_mod
    pipe = _pipe()
    ref = roblox.GameRef(place_id=100, name="Test Game")
    mcp = _RecoveryBridge(hook_after_force=False, hook_after_rejoin=False)
    saved = (pipeline_mod._FORCE_CLEAN_POLL_SECONDS,
             pipeline_mod._REJOIN_POLL_SECONDS)
    pipeline_mod._FORCE_CLEAN_POLL_SECONDS = 0.01
    pipeline_mod._REJOIN_POLL_SECONDS = 0.01
    try:
        ok = await pipe._recover_baseline(mcp, ref, [])
        assert not ok, "recovery must report failure when nothing clears the hook"
    finally:
        pipeline_mod._FORCE_CLEAN_POLL_SECONDS, pipeline_mod._REJOIN_POLL_SECONDS = saved


def test_recover_baseline_gives_up_when_stuck() -> None:
    asyncio.run(_give_up_case())


def test_force_clean_lua_is_pcall_safe() -> None:
    # The recovery payload must never hard-error inside the executor.
    from pipeline import _FORCE_CLEAN_LUA, _REJOIN_LUA
    assert _FORCE_CLEAN_LUA.count("pcall(") >= 4
    assert _REJOIN_LUA.startswith("pcall(")


# ------------------------------------------------------------ roblox.py
def test_query_variants_strip_filler() -> None:
    variants = roblox._query_variants("The Brookhaven RP!!")
    assert "The Brookhaven RP!!" in variants
    assert "brookhaven rp" in variants       # normalized
    assert "brookhaven" in variants          # rp stripped
    # "the " + " rp" both stripped
    assert "the brookhaven" in variants


def test_resolve_index_matches_variants() -> None:
    assert roblox._norm("the brookhaven rp") == "the brookhaven rp"
    # "the brookhaven rp" is not an index key, but the stripped variant is.
    variants = roblox._query_variants("the brookhaven rp")
    assert any(roblox._norm(v) in roblox.GAMES_INDEX for v in variants)


async def _search_mirror_fallback() -> None:
    calls = {"roblox": 0, "roproxy": 0}

    async def _fake_get_json(sess, url, timeout=25, **kwargs):
        if "roproxy" in url:
            calls["roproxy"] += 1
            return {"results": [{"placeId": 4924922222, "universeId": 314654282,
                                 "name": "Brookhaven RP"}]}
        calls["roblox"] += 1
        return None  # direct roblox.com call throttled / unreachable

    original = roblox._get_json
    roblox._get_json = _fake_get_json
    try:
        ref = await roblox.search_place(None, "brookhaven")
        assert ref is not None and ref.place_id == 4924922222
        assert calls["roblox"] >= 1, "primary endpoint must be tried first"
        assert calls["roproxy"] >= 1, "roproxy mirror must be the fallback"
    finally:
        roblox._get_json = original


def test_search_place_roproxy_fallback() -> None:
    asyncio.run(_search_mirror_fallback())
