"""A build may only be stopped by public code that is actually readable."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from game_web_research import prompt_hints, readable_only  # noqa: E402

LOADER = {"provider": "scriptblox", "title": "Auto Farm Hub",
          "url": "https://scriptblox.com/script/abc", "readable": False}
PLAIN = {"provider": "rscripts", "title": "AUTO SWEEP plain source",
         "url": "https://rscripts.net/script/def", "readable": True,
         "codeChars": 2400, "sourceIdeas": ["Auto Farm"]}
UNKNOWN = {"provider": "github", "title": "roblox-auto-sweep"}


def test_loaders_are_not_usable_evidence_of_availability():
    assert readable_only([LOADER, UNKNOWN]) == []


def test_readable_entry_is_kept():
    assert readable_only([LOADER, PLAIN]) == [PLAIN]


def test_readable_requires_the_explicit_flag():
    # Truthy non-True values must not pass; only an inspected script sets it.
    assert readable_only([{"readable": "yes"}, {"readable": 1}]) == []


def test_hints_label_readable_sources():
    text = prompt_hints([PLAIN, LOADER])
    assert "[readable public code]" in text.split("AUTO SWEEP")[1]
    loader_line = [line for line in text.splitlines() if line.startswith("- scriptblox")]
    assert loader_line and "readable public code" not in loader_line[0]


def test_hints_still_carry_the_untrusted_warning():
    assert "untrusted" in prompt_hints([PLAIN, LOADER]).lower()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
