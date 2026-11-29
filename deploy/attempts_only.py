PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

# keep trying rather than stopping at five
src = src.replace("        max_attempts: int = 5,\n", "        max_attempts: int = 12,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)

# no attempt counters in operator-visible text
src = src.replace(
    '''                    "Generating the script…"
                    if attempt == 1
                    else f"Generating the script (attempt {attempt} of {max_attempts})…"''',
    '''                    "Generating the script…"
                    if attempt == 1
                    else "Fixing the startup error and regenerating…"''',
)
src = src.replace(
    '''                    "Revising the script…"
                    if attempt == 1
                    else f"Revising the script (attempt {attempt} of {max_attempts})…"''',
    '''                    "Revising the script…"
                    if attempt == 1
                    else "Fixing the startup error and revising…"''',
)

import re
src = re.sub(r'log\.append\(f"attempt \{attempt\}: ([^"]*)"\)', r'log.append(f"\1")', src)

open(PATH, "w", encoding="utf-8", newline="").write(src)

print("budgets:", re.findall(r"max_attempts: int = (\d+)", src))
print("attempt text:", src.count("attempt {attempt}"))
