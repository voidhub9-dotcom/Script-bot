"""Public metadata reaches the prompt as a labelled claim, never a contract."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from game_web_research import prompt_hints  # noqa: E402

RESULTS = [
    {"provider": "rscripts", "title": "BEST INSTANT WIPE | AUTO SWEEP | AUTO DEPOSIT",
     "url": "https://rscripts.net/script/abc", "sourceIdeas": []},
    {"provider": "scriptblox", "title": "Auto Farm, Auto Clean, Upgrades & Base",
     "url": "https://scriptblox.com/script/abc", "sourceIdeas": ["Auto Collect", "Auto Sell"]},
]


def test_hints_include_provider_and_title():
    text = prompt_hints(RESULTS)
    assert "rscripts: BEST INSTANT WIPE | AUTO SWEEP | AUTO DEPOSIT" in text
    assert "scriptblox: Auto Farm, Auto Clean, Upgrades & Base" in text


def test_hints_state_untrusted_and_not_a_contract():
    text = prompt_hints(RESULTS).lower()
    assert "untrusted" in text
    assert "not a call contract" in text
    assert "never derive remote paths" in text


def test_readable_ideas_are_listed_but_not_code():
    text = prompt_hints(RESULTS)
    assert "readable ideas: Auto Collect, Auto Sell" in text


def test_empty_and_malformed_results_yield_nothing():
    assert prompt_hints([]) == ""
    assert prompt_hints([{}, {"title": ""}, None, "junk"]) == ""


def test_control_characters_are_scrubbed():
    text = prompt_hints([{"provider": "rscripts", "title": "evil\x00`{title}`\x1b[31m"}])
    assert "\x00" not in text and "`" not in text and "{" not in text and "\x1b" not in text


def test_block_is_capped():
    many = [{"provider": "rscripts", "title": f"Script {i}"} for i in range(40)]
    assert sum(1 for line in prompt_hints(many, limit=6).splitlines() if line.startswith("- ")) == 6


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
