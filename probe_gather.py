import asyncio

from config import load_env

load_env()

import pipeline
import roblox
from config import Config


async def main():
    pipe = pipeline.Pipeline(Config.from_env())
    ref = roblox.GameRef(place_id=85834455114754, universe_id=0, name='Bid For An Egg!')
    warnings = []
    ctx, client = await pipe._gather(ref, 'auto bid on eggs', warnings)
    print('CLIENT:', (client or '(none)')[:80])
    print('WARNINGS:', warnings)
    print('CTX len:', len(ctx))
    for section in ('### remote-call-sites', '### observed-remote-calls'):
        i = ctx.find(section)
        print('=' * 20, section, 'PRESENT' if i >= 0 else 'ABSENT')
        if i >= 0:
            j = ctx.find('\n### ', i + 5)
            print(ctx[i:(j if j > 0 else i + 2800)][:2800])

asyncio.run(main())
