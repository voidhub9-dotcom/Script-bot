PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

helper = '''
CODE_CHUNK = 1800
CODE_MAX_MESSAGES = 14


def _code_chunks(script: str, size: int = CODE_CHUNK) -> list[str]:
    """Split Lua on line boundaries so each chat message stays readable."""
    chunks: list[str] = []
    current: list[str] = []
    used = 0
    for line in script.splitlines():
        piece = line if len(line) <= size else line[:size]
        if used + len(piece) + 1 > size and current:
            chunks.append("\\n".join(current))
            current = []
            used = 0
        current.append(piece)
        used += len(piece) + 1
    if current:
        chunks.append("\\n".join(current))
    return chunks


async def post_code(target, script: str, filename: str) -> None:
    """Post the Luau source in the channel as fenced, size-safe messages."""
    import asyncio as _asyncio

    chunks = _code_chunks(script)
    if not chunks:
        return
    shown = chunks[:CODE_MAX_MESSAGES]
    for index, chunk in enumerate(shown, 1):
        title = f"Luau | {filename} ({index}/{len(chunks)})"
        try:
            await target.send(view=v2_text(title, "```lua\\n" + chunk + "\\n```"))
        except discord.HTTPException:
            LOG.warning("could not post code chunk %s", index)
            return
        await _asyncio.sleep(0.7)
    if len(chunks) > len(shown):
        try:
            await target.send(
                view=v2_text(
                    "Luau | remainder",
                    f"{len(chunks) - len(shown)} more chunk(s) are in the attached `.lua` "
                    "file - Discord message limits.",
                )
            )
        except discord.HTTPException:
            pass


'''

anchor = "async def post_script(target, result: Result, kind: str, version: int = 1) -> None:"
assert src.count(anchor) == 1
src = src.replace(anchor, helper.lstrip("\n") + anchor, 1)

old_tail = '''    await target.send(
        view=result_view(result, kind, f"**File:** `{filename}` · {lines} lines"),
        file=attachment,
    )
    if result.reasoning:'''
new_tail = '''    await target.send(
        view=result_view(result, kind, f"**File:** `{filename}` · {lines} lines"),
        file=attachment,
    )
    await post_code(target, result.script, filename)
    if result.reasoning:'''
if src.count(old_tail) == 1:
    src = src.replace(old_tail, new_tail, 1)
    print("ok inline code after file")
else:
    alt = old_tail.replace("·", "\ufffd")
    if src.count(alt) == 1:
        src = src.replace(alt, new_tail, 1)
        print("ok inline code after file (alt glyph)")
    else:
        print("ABORT: post_script tail not found")
        raise SystemExit(1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("discord code output wired")
