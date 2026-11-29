import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pipeline

BAD = (
    'local Library = loadstring(game:HttpGet("https://raw.githubusercontent.com/'
    '0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"))()\n'
    'local w = Library:Window({ Title = "x" })\n'
    'w:UpdateLabel("hello")\n'
    'getgenv().SnowyStudiosUnload = function() end\n'
    + "-- padding\n" * 40
)


def main() -> int:
    issues = pipeline._script_issues(BAD)
    print("issues:", issues)
    assert any("undefined Snowy method" in i for i in issues), issues

    good = open(
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "verified_snowy_break_and_steal_an_egg_v3.lua",
        ),
        encoding="utf-8",
    ).read()
    print("v3 issues:", pipeline._script_issues(good))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
