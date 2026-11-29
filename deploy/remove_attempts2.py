import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

src = src.replace(
    'await _emit(f"Attempt {attempt}/{max_attempts}: incomplete Lua output; regenerating")',
    'await _emit("Incomplete output; regenerating")',
)
src = re.sub(
    r'await _emit\(f"Attempt \{attempt\}/\{max_attempts\}: structural check failed: \{([^}]*)\}"\)',
    r'await _emit(f"Script check failed: {\1}")',
    src,
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("remaining counters removed:", src.count("Attempt {attempt}"))
