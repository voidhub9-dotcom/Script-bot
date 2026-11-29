import datetime
import os
import zipfile

from zip_rules import SKIP_DIRS, assert_no_secrets, should_skip_file

BASE = r"C:\Users\jonas\Documents\Default Project\scriptbot"
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M")
OUT = rf"C:\Users\jonas\Downloads\scriptbot_{STAMP}.zip"


count = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for root, dirs, files in os.walk(BASE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if should_skip_file(name):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, BASE)
            zf.write(path, os.path.join("scriptbot", rel))
            count += 1

assert_no_secrets(OUT)
print(OUT)
print(f"files={count} size_kb={os.path.getsize(OUT) / 1024:.1f}")
