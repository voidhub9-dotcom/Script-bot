import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\tests\test_mcp.py"
src = open(PATH, encoding="utf-8").read()

needle = 'if "SBSpyRead" in code'
print("needle count:", src.count(needle))
idx = src.find(needle)
print(repr(src[idx - 40:idx + 260]))
