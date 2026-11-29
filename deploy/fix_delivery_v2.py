PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

# 1. result_view takes an optional note line (file name + size)
old_def = '''def result_view(result: Result, kind: str) -> discord.ui.LayoutView:
    badge = "Load checked" if result.verified else "Unverified"
    lines = [
        f"**Game:** {result.game.label()} (`{result.game.place_id}`)",
        f"**Run:** {kind}",
        f"**Provider:** {result.provider}",
    ]'''
new_def = '''def result_view(result: Result, kind: str, note: str = "") -> discord.ui.LayoutView:
    badge = "Load checked" if result.verified else "Unverified"
    lines = [
        f"**Game:** {result.game.label()} (`{result.game.place_id}`)",
        f"**Run:** {kind}",
        f"**Provider:** {result.provider}",
    ]
    if note:
        lines.append(note)'''
assert src.count(old_def) == 1
src = src.replace(old_def, new_def, 1)

# 2. never send content with a Components-V2 view
old_send = '''    await target.send(
        content=f"{filename} · {lines} lines",
        view=result_view(result, kind),
        file=attachment,
    )'''
new_send = '''    # Discord rejects `content` on Components-V2 messages, so the caption
    # lives inside the card instead.
    await target.send(
        view=result_view(result, kind, f"**File:** `{filename}` · {lines} lines"),
        file=attachment,
    )'''
if src.count(old_send) != 1:
    # tolerate the replacement character variant of the separator
    alt = '''    await target.send(
        content=f"{filename} \ufffd {lines} lines",
        view=result_view(result, kind),
        file=attachment,
    )'''
    if src.count(alt) == 1:
        src = src.replace(alt, new_send, 1)
        print("ok caption (alt glyph)")
    else:
        print("ABORT: delivery block not found")
        raise SystemExit(1)
else:
    src = src.replace(old_send, new_send, 1)
    print("ok caption")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("delivery fixed")
