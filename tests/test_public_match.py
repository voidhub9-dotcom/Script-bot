"""A public match must come from the script's own claim, not the game name."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from game_web_research import strong_match  # noqa: E402

RESULTS = [
    {"provider": "rscripts", "title": "BEST INSTANT WIPE | AUTO SWEEP | AUTO DEPOSIT | AUTO UPGRADE",
     "summary": "", "url": "https://rscripts.net/script/abc"},
    {"provider": "scriptblox", "title": "Auto Farm, Auto Clean, Upgrades & Base",
     "summary": "Sweep The Moon", "url": "https://scriptblox.com/script/abc"},
]


def test_exact_feature_title_matches():
    found = strong_match(RESULTS, "Auto Sweep")
    assert [f["provider"] for f in found] == ["rscripts"], found


def test_game_name_in_summary_does_not_manufacture_a_match():
    found = strong_match(RESULTS, "Auto Sweep")
    assert all(f["provider"] != "scriptblox" for f in found), found


def test_other_features_match_their_own_entries():
    assert [f["provider"] for f in strong_match(RESULTS, "Auto Farm")] == ["scriptblox"]
    assert [f["provider"] for f in strong_match(RESULTS, "Auto Deposit")] == ["rscripts"]


def test_unrelated_request_matches_nothing():
    assert strong_match(RESULTS, "Teleport to moon") == []
    assert strong_match(RESULTS, "") == []
    assert strong_match(RESULTS, "To be or not") == []


def test_filler_words_are_ignored():
    assert [f["provider"] for f in strong_match(RESULTS, "please build auto sweep for me")] == ["rscripts"]


def test_readable_ideas_can_establish_a_match():
    entry = [{"provider": "scriptblox", "title": "Universal",
              "summary": "Sweep The Moon", "sourceIdeas": ["Auto Collect"]}]
    assert strong_match(entry, "Auto Collect") == entry


def test_matches_are_capped():
    many = [{"provider": "rscripts", "title": "AUTO SWEEP"} for _ in range(9)]
    assert len(strong_match(many, "Auto Sweep", limit=3)) == 3


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
