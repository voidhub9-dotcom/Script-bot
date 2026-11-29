import re

import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

CUTE = re.compile(
    r'[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\U0001F1E6-\U0001F1FF\uFE0F]'
)
skip_words = ("bestie", "cutie", "made with", "Ready to", "vibe")

seen = set()
for m in re.finditer(r'"[^"\n]{3,200}"', src):
    text = m.group(0)
    if CUTE.search(text) or any(w.lower() in text.lower() for w in skip_words):
        if text not in seen:
            seen.add(text)
            print(text)
