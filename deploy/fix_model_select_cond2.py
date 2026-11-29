PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

old = (
    '                if model and ("openrouter.ai" not in self.url or '
    '("/" in model and not any(ch.isspace() for ch in model))):'
)
new = (
    '                explicit_model = "/" in model and not any(ch.isspace() for ch in model)\n'
    '                # Fallback slots (name contains ":") keep their own model so a\n'
    '                # throttled primary does not push its id onto the backup.\n'
    '                if model and ("openrouter.ai" not in self.url or (explicit_model and ":" not in self.name)):'
)
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("model override conditioned on provider slot")
