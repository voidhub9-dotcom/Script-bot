import os

TMP = os.path.join(os.environ["TEMP"], "vpspull")
KEYS = [
    "snowy.luau",
    "BridgeURL",
    "ui.File",
    "post_code",
    "MODEL_OPTIONS",
    "ProviderRateLimited",
    "Retry-After",
    "cooldown",
    "preflight",
    "vararg",
    "stitch",
    "_execution_wrapper",
    "_observed_calls",
    "_collect_remote_calls",
    "failed_candidates",
    "attempt",
]

for name in ("pipeline.py", "discord_app.py", "llm.py"):
    path = os.path.join(TMP, name)
    src = open(path, encoding="utf-8", errors="replace").read()
    print("=" * 20, name, len(src), "bytes")
    for key in KEYS:
        count = src.count(key)
        if count:
            print(f"  {key}: {count}")
