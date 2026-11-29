import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm import extract_lua_info

FENCE = "`" * 3


def main() -> int:
    truncated = "Sure!\n" + FENCE + "lua\n-- Snowy\nlocal x = 1\nlocal y = 2"
    script, cut = extract_lua_info(truncated)
    assert cut is True and "local x = 1" in script, (cut, script[:60])
    print("truncated ok:", cut, len(script))

    whole = FENCE + "lua\nprint(1)\n" + FENCE
    script, cut = extract_lua_info(whole)
    assert script == "print(1)" and cut is False, (script, cut)
    print("complete ok")

    script, cut = extract_lua_info("no code here")
    assert script == "" and cut is False
    print("prose ok")

    raw = "local a = 1\nlocal b = 2"
    script, cut = extract_lua_info(raw)
    assert script == raw and cut is True
    print("bare lua ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
