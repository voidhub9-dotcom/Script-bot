PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

old = (
    'if model and ("openrouter.ai" not in self.url or '
    '(self.name == "openrouter" and "/" in model and not any(ch.isspace() for ch in model))):'
)
new = (
    'if model and ("openrouter.ai" not in self.url or '
    '("/" in model and not any(ch.isspace() for ch in model))):'
)
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("model selection condition relaxed")
