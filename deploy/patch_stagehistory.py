import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()


def sub(old, new, label, count=1):
    global src
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x (wanted {count})")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


# 1. helper: keep a scrolling history so failure reasons stay visible
sub(
    '''async def _safe_edit(message, title: str, description: str) -> None:
    """Edit an in-channel progress message; never raises."""
    try:
        await message.edit(view=v2_text(title, description[:4000]))
    except discord.HTTPException:
        LOG.warning("progress edit failed")''',
    '''async def _safe_edit(message, title: str, description: str) -> None:
    """Edit an in-channel progress message; never raises."""
    try:
        await message.edit(view=v2_text(title, description[:4000]))
    except discord.HTTPException:
        LOG.warning("progress edit failed")


def _progress_writer(message, title: str = "💖 Working 💖", keep: int = 6):
    """Stage writer that keeps recent stages visible instead of overwriting."""
    history: list[str] = []

    async def write(text: str) -> None:
        stripped = text.strip()
        if not stripped:
            return
        if not history or history[-1] != stripped:
            history.append(stripped)
        body = "\\n".join(history[-keep:])
        await _safe_edit(message, title, body)

    return write''',
    "writer/helper",
)

# 2. auto-generate flow
sub(
    '''    async def _stage(text: str) -> None:
        await _safe_edit(prog, "💖 Working 💖", text)''',
    '''    _stage = _progress_writer(prog)''',
    "writer/auto",
)

# 3. reverify flow (prog optional)
sub(
    '''        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "💖 Working 💖", text)''',
    '''        _stage = _progress_writer(prog) if prog is not None else None''',
    "writer/reverify",
    count=2,
)

# 4. menu generate flow
sub(
    '''        async def _stage(text: str) -> None:
            await _safe_edit(prog, "💖 Working 💖", text)''',
    '''        _stage = _progress_writer(prog)''',
    "writer/generate",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("history writer wired")
