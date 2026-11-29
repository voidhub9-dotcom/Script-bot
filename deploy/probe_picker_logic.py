import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm_cli import match_card, picker_cards, status_matches

BAR = chr(9474)
MARK = chr(8250)
PANES = [
    f" {BAR}   Nemotron 3.5 Lightning \u2022 high \u00b7 Fast",
    f" {BAR}   Glyph Cluster \u2022 high \u00b7 Stealth preview",
    f" {BAR} {MARK} DeepSeek V4.1 Flash 10/17 \u2022 high \u00b7 Smart",
    f" {BAR}   DeepSeek V4.1 Flash Slow \u2022 high \u00b7 Slow",
]


def main() -> int:
    cards = picker_cards("\n".join(PANES))
    assert len(cards) == 4, cards
    marked = [i for i, (m, _) in enumerate(cards) if m]
    assert marked == [2], cards
    print("parse ok:", cards[2])

    assert match_card(cards, "Nemotron 3.5 Lightning") == 0
    assert match_card(cards, "Glyph Cluster") == 1
    assert match_card(cards, "DeepSeek V4.1 Flash Slow") == 3
    assert match_card(cards, "Nothing Here") == -1
    print("match ok")

    assert status_matches("Nemotron 3.5 Lightning", "Nemotron 3.5 Lightning")
    assert not status_matches("DeepSeek V4.1 Flash 10/17", "Nemotron 3.5 Lightning")
    print("status ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
