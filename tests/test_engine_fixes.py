from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import roblox  # noqa: E402
from config import Config  # noqa: E402
from llm import LLMClient, LLMError, ChainedLLM  # noqa: E402
from mcp_client import MCPError, _SessionGone  # noqa: E402
from pipeline import Pipeline  # noqa: E402
from store import Store  # noqa: E402

SCRIPT = "```lua\nprint('hi')\n```"


async def _serve_json(body, status=200):
    app = web.Application()

    async def handler(request: web.Request) -> web.Response:
        return web.json_response(body, status=status)

    app.router.add_post("/v1/chat/completions", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[attr-defined]
    return runner, f"http://127.0.0.1:{port}/v1/chat/completions"


# ---------------------------------------------------------------- llm.py
async def _non_dict_cases() -> None:
    for bad in (True, [1, 2, 3], "just a string", 42):
        runner, url = await _serve_json(bad)
        try:
            client = LLMClient(api_key="k", model="m", url=url, timeout=10)
            try:
                await client.chat([{"role": "user", "content": "hi"}])
            except LLMError:
                pass  # expected: converted, not AttributeError
            else:
                raise AssertionError(f"expected LLMError for body {bad!r}")
        finally:
            await runner.cleanup()


def test_non_dict_json_raises_llmerror_not_attributeerror() -> None:
    asyncio.run(_non_dict_cases())


async def _malformed_choices_cases() -> None:
    for bad in ({"choices": ["nope"]}, {"choices": [{"message": "not-a-dict"}]}):
        runner, url = await _serve_json(bad)
        try:
            client = LLMClient(api_key="k", model="m", url=url, timeout=10)
            try:
                await client.chat([{"role": "user", "content": "hi"}])
            except LLMError:
                pass
            else:
                raise AssertionError(f"expected LLMError for body {bad!r}")
        finally:
            await runner.cleanup()


def test_malformed_choices_raise_llmerror() -> None:
    asyncio.run(_malformed_choices_cases())


async def _chained_fallthrough() -> None:
    app = web.Application()
    calls = {"n": 0}

    async def handler(request: web.Request) -> web.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return web.json_response(["not", "an", "object"])
        return web.json_response(
            {"choices": [{"message": {"role": "assistant", "content": SCRIPT}}]}
        )

    app.router.add_post("/chat/completions", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[attr-defined]
    url = f"http://127.0.0.1:{port}/chat/completions"
    try:
        chain = ChainedLLM([
            LLMClient(api_key="k", model="m", url=url, timeout=10, name="first"),
            LLMClient(api_key="k", model="m", url=url, timeout=10, name="second"),
        ])
        answer = await chain.chat([{"role": "user", "content": "hi"}])
        assert "print" in answer
        assert calls["n"] == 2
        assert chain.last_provider == "second"
    finally:
        await runner.cleanup()


def test_chained_falls_through_on_non_dict_response() -> None:
    asyncio.run(_chained_fallthrough())


# ---------------------------------------------------------- mcp_client.py
def test_session_gone_is_mcp_error() -> None:
    # A session that dies again mid-retry must surface as a handled bridge
    # error, not an unknown exception type that aborts the run.
    assert issubclass(_SessionGone, MCPError)


# ------------------------------------------------------------ pipeline.py
def _pipeline(connect_host: str = "") -> Pipeline:
    config = Config.from_env()
    object.__setattr__(config, "connect_host", connect_host)
    return Pipeline(config)


def test_public_base_empty_tunnel_file_no_crash() -> None:
    home_file = os.path.expanduser("~/.mcp_tunnel_url")
    created = False
    if os.path.exists(home_file):
        with open(home_file, encoding="utf-8") as handle:
            existing = handle.read().strip().split()
        if existing:
            print("SKIP: a live tunnel URL file exists; not touching it")
            return
    with open(home_file, "w", encoding="utf-8") as handle:
        handle.write("   \n")
    created = True
    try:
        pipe = _pipeline(connect_host="http://fallback.example")
        # Must not raise IndexError and must fall back to connect_host.
        assert pipe._public_base() == "http://fallback.example"
    finally:
        if created:
            os.unlink(home_file)


class _FakeMCP:
    def __init__(self, output: str) -> None:
        self.output = output

    def find_tool(self, *names):
        return names[0] if names else None

    def arg_key(self, tool, *names):
        return names[0] if names else None

    async def call_tool(self, name, arguments=None):
        return self.output


async def _probe_huge() -> None:
    pipe = _pipeline()
    ref = roblox.GameRef(place_id=123)
    # "1e999" parses as infinity; int() raises OverflowError, not ValueError.
    mcp = _FakeMCP("game.PlaceId = 1e999")
    assert await pipe._probe_place(mcp, ref) is False


def test_probe_place_huge_scientific_token_no_overflow() -> None:
    asyncio.run(_probe_huge())


async def _candidate_save() -> None:
    pipe = _pipeline()
    ref = roblox.GameRef(place_id=1, name="T")
    saved = await asyncio.to_thread(
        pipe._save_failed_candidate, ref, 1, "-- x", ["boom"]
    )
    assert saved.endswith(".lua") and os.path.isfile(saved)


def test_failed_candidate_save_is_offloaded() -> None:
    asyncio.run(_candidate_save())


# -------------------------------------------------------------- roblox.py
async def _enrich_null_creator() -> None:
    app = web.Application()

    async def games(request: web.Request) -> web.Response:
        return web.json_response(
            {"data": [{"name": "Test Game", "creator": None, "playing": 5}]}
        )

    app.router.add_get("/v1/games", games)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[attr-defined]
    try:
        session = roblox.make_session(5)
        try:
            ref = roblox.GameRef(place_id=1, universe_id=7)
            ref = await roblox.enrich(session, ref)
            # The key assertion: a null creator must not raise AttributeError.
            assert isinstance(ref.creator, str)
        finally:
            await session.close()
    finally:
        await runner.cleanup()


def test_enrich_null_creator_no_crash() -> None:
    asyncio.run(_enrich_null_creator())


async def _resolve_stale() -> None:
    class _DeadSession:
        async def get(self, url, **kwargs):
            raise OSError("offline")

    async def _search(session, q):
        return None

    original = roblox.search_place
    roblox.search_place = _search
    try:
        await roblox.resolve(_DeadSession(), "stale-query")  # type: ignore[arg-type]
    except roblox.RobloxError:
        pass
    finally:
        roblox.search_place = original


def test_resolve_cache_evicts_expired() -> None:
    roblox._resolve_cache.clear()
    stale_ts = time.monotonic() - roblox._RESOLVE_TTL - 1
    roblox._resolve_cache["stale-query"] = (stale_ts, roblox.GameRef(place_id=1))
    asyncio.run(_resolve_stale())
    assert "stale-query" not in roblox._resolve_cache


# --------------------------------------------------------------- store.py
def test_corrupt_session_file_is_preserved() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(tmp)
        path = store._session_path(424242)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not valid json")
        assert store.load_session(424242) is None
        assert os.path.isfile(path + ".corrupt")
        with open(path + ".corrupt", encoding="utf-8") as handle:
            assert handle.read() == "{not valid json"
        # A fresh save starts from scratch instead of silently overwriting.
        store.save_session({"channel_id": 424242, "turns": []})
        loaded = store.load_session(424242)
        assert loaded is not None and loaded["channel_id"] == 424242
