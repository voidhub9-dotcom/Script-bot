import os

TMP = os.path.join(r"C:\Users\jonas\AppData\Local\Temp\opencode\prodzip", "scriptbot")
src = open(os.path.join(TMP, "pipeline.py"), encoding="utf-8").read()

markers = [
    "Snowy unload hook not registered",
    "Snowy unload hook callable",
    "Snowy unload hook not callable",
    "no new ScreenGui",
    "A GUI alone no longer passes",
]
for m in markers:
    print(repr(m), "->", src.count(m))

idx = src.find("Snowy unload hook")
print("...")
print(src[max(0, idx - 1200):idx + 400])
