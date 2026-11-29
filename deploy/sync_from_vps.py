import os
import shutil

SRC = os.path.join(os.environ["TEMP"], "sbsync", "scriptbot")
DST = r"C:\Users\jonas\Documents\Default Project\scriptbot"

SKIP_DIRS = {".fbcli_work", "__pycache__", "data", ".venv", ".git"}
SKIP_SUFFIX = (".bak", ".bak2", ".bak3", ".bak4", ".bak5", ".pyc")

copied, skipped = [], 0
for root, dirs, files in os.walk(SRC):
    dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
    for name in files:
        if name.endswith(SKIP_SUFFIX) or name == ".env":
            skipped += 1
            continue
        src = os.path.join(root, name)
        rel = os.path.relpath(src, SRC)
        dst = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel)

print(f"copied {len(copied)} files, skipped {skipped}")
for rel in sorted(copied):
    if rel.count(os.sep) == 0 or rel.startswith("tests"):
        print(" ", rel)
