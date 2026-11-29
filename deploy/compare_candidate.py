import os

TMP = os.path.join(r"C:\Users\jonas\AppData\Local\Temp\opencode\prodzip", "scriptbot")
BASE = r"C:\Users\jonas\Documents\Default Project\scriptbot"

CHECKS = [
    ("STOP button", "scriptbot:stop", True),
    ("model dropdown", "ModelSelect", True),
    ("File component", "discord.ui.File", True),
    ("progress writer", "_progress_writer", True),
    ("BusyRun", "BusyRun", True),
    ("hook tolerance", "Snowy unload hook not registered", True),
    ("no attempt text", "Attempt {attempt}", False),
    ("no MODEL_OPTIONS", "MODEL_OPTIONS", True),
    ("openrouter key", "OPENROUTER_API_KEY", True),
    ("fallback models", "OPENROUTER_FALLBACK_MODELS", True),
    ("anti-afk enable", "MCP_EnableAntiAFK", True),
    ("selected-game", "selected-game.json", True),
    ("patched panel route", "channelIdRaw", True),
    ("test_panel_selection", "selected-game", True),
]

FILES = {
    "discord_app.py": None, "pipeline.py": None, "llm.py": None,
    "config.py": None, "roblox.py": None, "store.py": None,
}

for rel in list(FILES):
    for base in (TMP, BASE):
        p = os.path.join(base, rel)
        with open(p, encoding="utf-8", errors="replace") as handle:
            FILES[rel + "@" + ("zip" if base == TMP else "local")] = handle.read()

print(f"{'check':28} {'zip':8} {'local':8}")
for label, needle, want in CHECKS:
    hits = {}
    for key in ("zip", "local"):
        for rel in ("discord_app.py", "pipeline.py", "llm.py", "config.py", "store.py", "roblox.py"):
            if needle in FILES[f"{rel}@{key}"]:
                hits.setdefault(key, []).append(os.path.basename(rel).replace(".py", ""))
    z = ",".join(hits.get("zip", [])) or "-"
    l = ",".join(hits.get("local", [])) or "-"
    print(f"{label:28} {z:8} {l:8}")
