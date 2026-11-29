PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

# 1. result_view can embed a file component (required by Components V2)
old_def = '''def result_view(result: Result, kind: str, note: str = "") -> discord.ui.LayoutView:'''
new_def = '''def result_view(result: Result, kind: str, note: str = "", attachment=None) -> discord.ui.LayoutView:'''
assert src.count(old_def) == 1
src = src.replace(old_def, new_def, 1)

old_ret = '''    color = GREEN if result.verified else RED
    return v2_text(f"{badge} - {kind}", "\\n".join(lines)[:4000], color)'''
new_ret = '''    color = GREEN if result.verified else RED
    view = v2_text(f"{badge} - {kind}", "\\n".join(lines)[:4000], color)
    if attachment is not None:
        # Components-V2 messages only surface files attached as a component.
        try:
            view.children[0].add_item(discord.ui.File(attachment))
        except Exception:
            LOG.warning("could not embed the .lua as a file component")
    return view'''
assert src.count(old_ret) == 1, src.count(old_ret)
src = src.replace(old_ret, new_ret, 1)

# 2. delivery: send the view only, file rides inside it
old_send = '''    # Discord rejects `content` on Components-V2 messages, so the caption
    # lives inside the card instead.
    await target.send(
        view=result_view(result, kind, f"**File:** `{filename}` · {lines} lines"),
        file=attachment,
    )'''
new_send = '''    # Components V2: `content` is rejected and a plain `file=` attachment is
    # not rendered, so the file is embedded as a view component instead.
    view = result_view(
        result, kind, f"**File:** `{filename}` · {lines} lines", attachment=attachment
    )
    await target.send(view=view)'''
if src.count(old_send) == 1:
    src = src.replace(old_send, new_send, 1)
    print("ok send via view")
else:
    alt = old_send.replace("·", "\ufffd")
    assert src.count(alt) == 1, "delivery block not found"
    src = src.replace(alt, new_send, 1)
    print("ok send via view (alt glyph)")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("file component wired")
