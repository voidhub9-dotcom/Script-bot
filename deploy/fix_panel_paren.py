PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\deploy\bridge-panel-route.ts"
src = open(PATH, encoding="utf-8").read()
old = '        source: "most-recent-session",\n    }));'
new = '        source: "most-recent-session",\n    });'
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("fixed closing paren")
