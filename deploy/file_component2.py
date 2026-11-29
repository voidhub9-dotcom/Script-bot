PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

old = '''    view = result_view(
        result, kind, f"**File:** `{filename}` · {lines} lines", attachment=attachment
    )
    await target.send(view=view)'''
new = '''    view = result_view(
        result, kind, f"**File:** `{filename}` · {lines} lines", attachment=attachment
    )
    # The File component points at attachment://<name>, so the upload must ride
    # along with the message for the component to resolve.
    await target.send(view=view, file=attachment)'''

if src.count(old) == 1:
    src = src.replace(old, new, 1)
else:
    alt = old.replace("·", "\ufffd")
    assert src.count(alt) == 1, "send block not found"
    src = src.replace(alt, new, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("attachment uploaded with the component")
