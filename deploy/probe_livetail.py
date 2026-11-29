import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm_cli import live_tail

BAR = chr(9474)
TL = chr(9484)
TR = chr(9488)
BL = chr(9492)
BR = chr(9496)
H = chr(9472)

PANE = f"""{TL}{H * 40}{TR}
{BAR}  {chr(9617)}Add to the current task (/ for commands){BAR}
{BL}{H * 40}{BR}
 DeepSeek V4.1 Flash 10/17 {chr(8226)} high {chr(183)} ~/work {chr(183)} /model to change
 working...                                      3m 6s  {chr(9632)} Esc
local function buildUi(root)
    local frame = Instance.new("Frame")
    frame.Size = UDim2.fromOffset(500, 320)
    frame.Parent = root
    return frame
end
local ui = buildUi(playerGui)
ui.Visible = true
"""


def main() -> int:
    out = live_tail(PANE)
    print("--- preview ---")
    print(out)
    lines = out.splitlines()
    assert len(lines) <= 8, lines
    assert any("buildUi" in line for line in lines), lines
    assert not any("Add to the current task" in line for line in lines), lines
    assert not any("/model to change" in line for line in lines), lines
    assert "working..." not in out.lower()
    print("--- ok,", len(lines), "lines ---")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
