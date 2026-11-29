from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import discord  # noqa: E402

import discord_app  # noqa: E402

CLIENT_LINE = (
    "* b3312c86-1029 | Sunysfrreal @ Bid For An Egg! "
    "(place=85834455114754 job=abc http mobile=Delta/Mobile)"
)


class DashTextTests(unittest.TestCase):
    def test_connected(self) -> None:
        header, body, color = discord_app.dash_texts(
            CLIENT_LINE, ["Money: 32222", "Wins: 3"], live=True
        )
        self.assertIn("Dashboard", header)
        self.assertIn("Sunysfrreal", body)
        self.assertIn("Bid For An Egg", body)
        self.assertIn("Money: 32222", body)
        self.assertIn("Wins: 3", body)
        self.assertEqual(color, discord_app.GREEN)

    def test_no_client(self) -> None:
        header, body, color = discord_app.dash_texts("", [], live=False)
        self.assertIn("No client connected", body)
        self.assertIn("waiting", body)
        self.assertEqual(color, discord_app.PINK)

    def test_stats_capped(self) -> None:
        _, body, _ = discord_app.dash_texts(
            CLIENT_LINE, [f"Stat{i}: {i}" for i in range(30)], live=True
        )
        self.assertIn("Stat0", body)
        self.assertNotIn("Stat20", body)

    def test_markdown_escaped(self) -> None:
        _, body, _ = discord_app.dash_texts(
            CLIENT_LINE.replace("Sunysfrreal", "Sun*real"), ["A: 1"], live=True
        )
        self.assertIn("Sun\\*real", body)


class DashboardViewTests(unittest.TestCase):
    def test_view_builds(self) -> None:
        view = discord_app.DashboardView(
            bot=None,
            session={"place_id": 85834455114754, "game": "Bid For An Egg!"},
            user_name="tester",
            client_line=CLIENT_LINE,
            stats=["Money: 32222"],
            thumb=None,
        )
        self.assertIsInstance(view, discord.ui.LayoutView)

    def test_refresh_keeps_context(self) -> None:
        view = discord_app.DashboardView(
            bot=None,
            session={"place_id": 1, "game": "G"},
            user_name="tester",
        )
        fresh = view.refresh(CLIENT_LINE, ["Wins: 4"], live=True)
        self.assertEqual(fresh.session, view.session)
        self.assertEqual(fresh.user_name, "tester")
        self.assertEqual(fresh.thumb, view.thumb)


if __name__ == "__main__":
    unittest.main()
