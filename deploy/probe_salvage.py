import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline import _salvage_lua

BODY = "\n".join("-- filler line %d" % i for i in range(40))
CASES = [
    ("prose then code", "Here is the script.\nlocal Library = loadstring(game:HttpGet(\"url\"))()\nlocal w = Library:Window({})\n" + BODY),
    ("fence cut open", "```lua\nlocal a = 1\n" + BODY),
    ("prose only", "I cannot help with that request."),
    ("tiny", "local x = 1"),
]


def main() -> int:
    for label, text in CASES:
        got = _salvage_lua(text)
        print(f"{label}: {'ok' if got else 'empty'} ({len(got.splitlines())} lines)")
    assert _salvage_lua(CASES[0][1])
    assert _salvage_lua(CASES[1][1])
    assert _salvage_lua(CASES[2][1]) == ""
    assert _salvage_lua(CASES[3][1]) == ""
    print("salvage ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
