from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, str(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import discord  # noqa: E402

import store  # noqa: E402
from config import Config  # noqa: E402
from discord_app import (  # noqa: E402
    ChannelMenuView,
    DetailModal,
    GameModal,
    MenuView,
    failure_view,
    result_view,
    v2_text,
)
from pipeline import Result  # noqa: E402
import roblox  # noqa: E402


def _walk(item):
    yield item
    for child in getattr(item, "children", []) or []:
        yield from _walk(child)


def _texts(view) -> list:
    return [i.content for i in _walk(view) if type(i).__name__ == "TextDisplay"]


def test_embeds() -> None:
    thing = v2_text("Build complete", "hello")
    bodies = _texts(thing)
    assert any("Build complete" in body for body in bodies), bodies
    assert not any("\U0001f496" in body for body in bodies), bodies
    result = Result(
        game=roblox.GameRef(place_id=1, name="G"),
        script="print(1)",
        provider="x",
        verified=True,
        attempts=1,
        verification=["console clean"],
    )

    rendered = result_view(result, "generate")
    assert any("UI startup checked" in body for body in _texts(rendered))
    failed = failure_view("generate", ["bad"])
    assert any("Failed" in body for body in _texts(failed))
    print("embeds: ok")


def test_menu_view() -> None:
    from discord_app import ScriptBot

    bot = ScriptBot(Config(discord_token="x", freebuff_cli=True))
    view = MenuView(bot, {})
    items = list(_walk(view))
    kinds = sorted(type(item).__name__ for item in items)
    assert kinds.count("Button") == 2, kinds
    assert not any(isinstance(i, discord.ui.Select) for i in items), kinds
    plain_items = list(_walk(MenuView(ScriptBot(Config(discord_token="x")), {})))
    plain_kinds = sorted(type(item).__name__ for item in plain_items)
    assert plain_kinds.count("Button") == 2, plain_kinds
    assert not any(isinstance(i, discord.ui.Select) for i in plain_items), plain_kinds
    modal = GameModal(bot)
    assert len(modal.children) == 2
    detail = DetailModal(bot, "fix", "t", "p")
    assert len(detail.children) == 1
    print("menu view: ok")


def test_channel_view() -> None:
    from discord_app import ScriptBot

    bot = ScriptBot(Config(discord_token="x"))
    view = ChannelMenuView(bot)
    ids = sorted(item.custom_id for item in _walk(view) if hasattr(item, "custom_id"))
    assert ids == [
        "scriptbot:fix",
        "scriptbot:info",
        "scriptbot:phone-status",
        "scriptbot:reverify",
        "scriptbot:rewrite",
        "scriptbot:stop",
        "scriptbot:update",
    ], ids
    print("channel view: ok")


def test_store() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        storage = store.Store(tmp)
        assert store.slugify("Break and Steal an Egg!", 123) == "break-and-steal-an-egg"
        assert store.slugify("", 0) == "game"
        assert store.slugify("!!!", 0) == "game"
        assert storage.load_session(9) is None
        session = store.new_session(1, 9, "G", 123, None, "Opus")
        storage.save_session(session)
        storage.save_script(9, 1, "print(1)")
        back = storage.load_session(9)
        assert back and back["game"] == "G"
        assert storage.get_script(9, 1) == "print(1)"
        storage.append_turn(9, "generate", "req", "print(2)", True, 1, "p", "m", ["ok"])
        back = storage.load_session(9)
        assert back["current_version"] == 1
        assert len(back["turns"]) == 1
        assert storage.get_script(9) == "print(2)"
        storage.log_history({"a": 1})
        assert os.path.isfile(os.path.join(tmp, "history.jsonl"))
    print("store: ok")


def test_presence_gate() -> None:
    from discord_app import _should_autobuild
    import store as store_mod

    with tempfile.TemporaryDirectory() as tmp:
        storage = store_mod.Store(tmp)
        assert storage.list_sessions() == []
        assert _should_autobuild({}) is False
        assert _should_autobuild({"place_id": 1}) is True
        assert _should_autobuild({"place_id": 1, "current_version": 1}) is False
        assert _should_autobuild({"place_id": 1, "auto_built": True}) is False
        session = store_mod.new_session(1, 9, "G", 123, None, "")
        storage.save_session(session)
        listed = storage.list_sessions()
        assert len(listed) == 1 and listed[0]["channel_id"] == 9
        assert _should_autobuild(listed[0]) is True
        assert _should_autobuild({"place_id": 123, "auto_failures": 3}) is False
        assert _should_autobuild({"place_id": 123, "next_auto_attempt_at": "2999-01-01T00:00:00+00:00"}) is False
        assert _should_autobuild({"place_id": 123, "next_auto_attempt_at": "2020-01-01T00:00:00+00:00"}) is True
    print("presence gate: ok")


def main() -> int:
    test_embeds()
    test_menu_view()
    test_channel_view()
    test_store()
    test_presence_gate()
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
