import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RAW = '{"{\\"remote\\":\\"BuyEgg\\",\\"method\\":\\"FireServer\\",\\"args\\":[100]}",n=1}'

import pipeline


class FakeMCP:
    tool_defs = {"get-data-by-code": {"inputSchema": {"type": "object", "properties": {"code": {}}}}}

    def find_tool(self, *names):
        return "get-data-by-code"

    def arg_key(self, tool, *names):
        return "code"

    async def call_tool(self, tool, args):
        print("KEYS:", sorted(args.keys()))
        print("CODE-HAS-BSBSY:", "SBSpy" in str(args.get("code", "") or args.get(list(args)[0], "")))
        return RAW


async def main() -> int:
    out = await pipeline.Pipeline._read_spy(pipeline.Pipeline.__new__(pipeline.Pipeline), FakeMCP())
    print("SPY:", repr(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
