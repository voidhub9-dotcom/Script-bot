import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

src = open(PATH, encoding="utf-8").read()

subs = [
    (
        "context, client_name = await self._gather(ref, feature, warnings)",
        "context, client_name = await self._gather(ref, feature, warnings, on_stage=_emit, wait_for_client=verify)",
    ),
    (
        "context, client_name = await self._gather(ref, problem, warnings)",
        "context, client_name = await self._gather(ref, problem, warnings, on_stage=on_stage, wait_for_client=verify)",
    ),
    (
        "context, client_name = await self._gather(ref, change, warnings)",
        "context, client_name = await self._gather(ref, change, warnings, on_stage=on_stage, wait_for_client=verify)",
    ),
    (
        '_, client_name = await self._gather(ref, "", warnings)',
        '_, client_name = await self._gather(ref, "", warnings, on_stage=on_stage, wait_for_client=True)',
    ),
]

for old, new in subs:
    count = src.count(old)
    if count != 1:
        print("ABORT at %r: found %d" % (old[:60], count))
        sys.exit(1)
    src = src.replace(old, new, 1)
    print("ok:", old[:60])

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("wired ok")
