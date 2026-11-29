import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()
patches = []

# auto-generate (gen key)
patches.append((
    """    async def _stage(text: str) -> None:
        await _safe_edit(prog, "💖 Working 💖", text)

    try:
        ref = roblox.GameRef(""",
    """    _track_run(bot, f"gen:{place_id}", prog)

    async def _stage(text: str) -> None:
        await _safe_edit(prog, "💖 Working 💖", text)

    try:
        ref = roblox.GameRef(""",
))

# menu generate (gen key)
patches.append((
    """        async def _stage(text: str) -> None:
            await _safe_edit(prog, "💖 Working 💖", text)

        try:
            result = await bot.pipeline.generate(""",
    """        _track_run(bot, f"gen:{ref.place_id}", prog)

        async def _stage(text: str) -> None:
            await _safe_edit(prog, "💖 Working 💖", text)

        try:
            result = await bot.pipeline.generate(""",
))

# detail modal (rev key)
patches.append((
    """        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "💖 Working 💖", text)

        current = bot.store.get_script(channel.id)""",
    """        _track_run(bot, f"rev:{ref.place_id}", prog)

        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "💖 Working 💖", text)

        current = bot.store.get_script(channel.id)""",
))

# reverify (rev key)
patches.append((
    """        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "💖 Working 💖", text)

        import roblox""",
    """        _track_run(bot, f"rev:{ref.place_id}", prog)

        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "💖 Working 💖", text)

        import roblox""",
))

for i, (old, new) in enumerate(patches):
    count = src.count(old)
    if count != 1:
        print(f"patch {i}: found {count}x, ABORT")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print(f"patch {i}: ok")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("tracking wired")
