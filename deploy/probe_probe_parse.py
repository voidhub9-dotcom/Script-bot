import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TEXT = (
    "[client=abc place=Sweep The Moon job=d4ad96ac-054e-4c94-aafa-b5ef788a0e24]\n"
    '{"109576450376407,10772543706",n=1}'
)


def parse(text: str):
    payload = text.strip().splitlines()[-1]
    if payload.startswith("{"):
        payload = payload[1:]
        payload = re.sub(r",n=\d+\}$", "", payload)
        payload = payload.strip().strip('"')
    return [int(tok) for tok in re.findall(r"\d+", payload)]


def main() -> int:
    nums = parse(TEXT)
    print("parsed:", nums)
    assert nums[:2] == [109576450376407, 10772543706], nums
    print("probe parsing ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
