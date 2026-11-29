import os

BASE = r"C:\Users\jonas\Documents\Default Project\scriptbot"
CHECKS = {
    "pipeline.py": [
        ("hook tolerant", "Snowy unload hook not registered"),
        ("no attempt wording", "Attempt {attempt}"),
        ("preflight checks", "_preflight_issues"),
        ("vararg guard", "_vararg_misuse"),
        ("call observation", "_observed_calls"),
        ("lua stitching", "_stitch_lua"),
        ("failed candidates", "failed_candidates"),
        ("rate-limit stop", "rate-limited"),
        ("execution wrapper", "_execution_wrapper"),
    ],
    "discord_app.py": [
        ("file component", "ui.File"),
        ("no dropdown", "ModelSelect"),
        ("stop button", "scriptbot:stop"),
        ("progress history", "_progress_writer"),
    ],
    "llm.py": [
        ("bridge snowy first", 'snowy.luau'),
        ("rate limit class", "ProviderRateLimited"),
        ("retry-after", "Retry-After"),
        ("runtime safety rule", "Never call `:Disconnect()`"),
    ],
}

for name, checks in CHECKS.items():
    src = open(os.path.join(BASE, name), encoding="utf-8", errors="replace").read()
    print("=" * 16, name, len(src), "bytes")
    for label, needle in checks:
        present = needle in src
        want = not label.startswith("no ")
        verdict = "OK " if present == want else "DIFF"
        print(f"  {verdict} {label}: {'present' if present else 'absent'}")
