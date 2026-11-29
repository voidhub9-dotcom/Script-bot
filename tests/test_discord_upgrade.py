"""Tests for the Discord-layer hardening (error handlers, sync, dashboard)."""
from __future__ import annotations

import asyncio
import unittest
from pathlib import Path

import discord
from discord import app_commands

import discord_app
from config import Config


def _bot() -> discord_app.ScriptBot:
    return discord_app.ScriptBot(Config(data_dir="/tmp/sb-discord-tests", discord_token="x"))


class FakeInteraction:
    def __init__(self) -> None:
        self.responses: list[str] = []
        self.done = False

    async def followup_send(self, message: str, ephemeral: bool = False) -> None:
        self.responses.append(("followup", message, ephemeral))

    async def response_send(self, message: str, ephemeral: bool = False) -> None:
        self.responses.append(("response", message, ephemeral))


class ReportFailureTests(unittest.TestCase):
    def test_ctx_reply_path(self) -> None:
        class Ctx:
            def __init__(self):
                self.replied = []
            async def reply(self, message, mention_author=False):
                self.replied.append((message, mention_author))
        ctx = Ctx()
        asyncio.run(discord_app._report_command_failure(ctx, "boom"))
        self.assertEqual(ctx.replied, [("boom", False)])

    def test_failures_to_reply_are_swallowed(self) -> None:
        class Ctx:
            async def reply(self, message, mention_author=False):
                raise RuntimeError("channel gone")
        asyncio.run(discord_app._report_command_failure(Ctx(), "boom"))


class TreeErrorTests(unittest.TestCase):
    def test_known_errors_get_clean_messages(self) -> None:
        bot = _bot()
        cases = [
            (app_commands.CheckFailure(), "not allowed to use this command here"),
            (app_commands.CommandOnCooldown(None, 3.0), "Slow down"),
        ]
        for error, expect in cases:
            class _Resp:
                def __init__(self, sink):
                    self.sink = sink
                def is_done(self):
                    return False
                async def send_message(self, message, ephemeral=False):
                    self.sink.append(message)
            class _Foll:
                def __init__(self, sink):
                    self.sink = sink
                async def send(self, message, ephemeral=False):
                    self.sink.append(message)
            class Interaction:
                pass
            interaction = Interaction()
            sink = []
            interaction.response = _Resp(sink)
            interaction.followup = _Foll(sink)
            asyncio.run(bot._on_tree_error(interaction, error))
            self.assertTrue(any(expect in m for m in interaction.followup.sink),
                            (type(error).__name__, interaction.followup.sink))

    def test_invoke_error_is_contained(self) -> None:
        bot = _bot()
        try:
            raise RuntimeError("inner failure")
        except RuntimeError as exc:
            inner = exc

        @app_commands.command(name="x", description="d")
        async def _cmd(interaction): ...
        error = app_commands.CommandInvokeError(_cmd, inner)
        class _Resp:
            def __init__(self, sink):
                self.sink = sink
            def is_done(self):
                return False
            async def send_message(self, message, ephemeral=False):
                self.sink.append(message)
        class _Foll:
            def __init__(self, sink):
                self.sink = sink
            async def send(self, message, ephemeral=False):
                self.sink.append(message)
        class Interaction:
            pass
        interaction = Interaction()
        sink = []
        interaction.response = _Resp(sink)
        interaction.followup = _Foll(sink)
        asyncio.run(bot._on_tree_error(interaction, error))
        self.assertTrue(any("failed" in m for m in interaction.followup.sink))


class PrefixErrorTests(unittest.TestCase):
    def test_command_not_found_is_silent(self) -> None:
        bot = _bot()
        class Ctx:
            async def reply(self, *a, **k):
                raise AssertionError("CommandNotFound must not reply")
        asyncio.run(bot.on_command_error(Ctx(), discord.ext.commands.CommandNotFound("x")))


class MonitorsetResetTests(unittest.TestCase):
    def test_reset_wins_over_values(self) -> None:
        # The command body logic: reset must not be silently combined with new values.
        source = Path("discord_app.py").read_text(encoding="utf-8")
        start = source.index('async def monitorset')
        body = source[start:start + 2200]
        self.assertIn('if reset:', body)
        self.assertIn('(values ignored)', body)
        # Reset branch must not call monitor_settings.update
        reset_branch = body[body.index('if reset:'):body.index('elif provided:')]
        self.assertNotIn('monitor_settings.update', reset_branch)


class DashLoopTests(unittest.TestCase):
    def test_dash_loop_gives_up_after_repeated_snapshot_failures(self) -> None:
        calls = {"n": 0}

        class Pipeline:
            async def dash_snapshot(self, place):
                calls["n"] += 1
                raise RuntimeError("bridge down")

        class Message:
            async def edit(self, **kw):
                raise AssertionError("must not edit on snapshot failure")

        bot = _bot()
        bot.pipeline = Pipeline()

        class View:
            session = {"place_id": 1}
            def refresh(self, *a):
                raise AssertionError("no refresh expected")

        original = discord_app._DASH_INTERVAL
        discord_app._DASH_INTERVAL = 0.01
        try:
            async def run():
                task = asyncio.create_task(discord_app._dash_loop(bot, Message(), View(), "", []))
                try:
                    await asyncio.wait_for(task, timeout=5.0)
                except asyncio.TimeoutError:
                    task.cancel()
                    self.fail("dash loop did not give up after repeated failures")
            asyncio.run(run())
        finally:
            discord_app._DASH_INTERVAL = original
        self.assertGreaterEqual(calls["n"], 10)


if __name__ == "__main__":
    unittest.main()
