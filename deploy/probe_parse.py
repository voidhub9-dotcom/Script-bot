import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pipeline

MOCK_REPLY = (
    '{"{\\"remote\\":\\"BuyEgg\\",\\"method\\":\\"FireServer\\",'
    '\\"args\\":[100]}",n=1}'
)


def main() -> int:
    out = pipeline.Pipeline._parse_client_values(MOCK_REPLY)
    print("parsed:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
