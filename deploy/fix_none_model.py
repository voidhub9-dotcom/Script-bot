PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

old = '                explicit_model = "/" in model and not any(ch.isspace() for ch in model)'
new = '                explicit_model = bool(model) and "/" in model and not any(ch.isspace() for ch in model)'
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("guarded against model=None")
