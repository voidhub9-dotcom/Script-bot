import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pipeline

BAD = 'local w = Library:Window({ Title = "x" })\nw:Set("y")\n' + "-- pad\n" * 80
ATTR = 'local w = Library:Window({})\nw:SetAttribute("a", 1)\n' + "-- pad\n" * 80


def main() -> int:
    bad = [i for i in pipeline._script_issues(BAD) if "Set" in i]
    attr = [i for i in pipeline._script_issues(ATTR) if "Set" in i]
    print(":Set caught:", bad)
    print(":SetAttribute false positive:", attr)
    assert bad, "guard missed :Set"
    assert not attr, "guard flags :SetAttribute"
    print("guard ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
