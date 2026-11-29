import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

# 1. keep trying instead of stopping at 5
src = src.replace("        max_attempts: int = 5,\n", "        max_attempts: int = 12,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
print("budgets:", [m.group(1) for m in re.finditer(r"max_attempts: int = (\d+)", src)])

# 2. no attempt counters visible anywhere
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
src = re.sub(r'log\.append\(f"attempt \{attempt\}: ([^"]*)"\)', r'log.append(f"\1")', src)
print("attempt strings left:", len(re.findall(r"attempt \{attempt\}", src)))

# 3. static guard: Snowy has no Update/UpdateLabel/SetTitle/SetSubtitle/SetText/Set
old = '''        (bool(re.search(r"\\bCallback\\s*=\\s*function\\s*\\([^)]*\\)\\s*end\\b", code)),
         "empty UI callback found"),
    )'''
new = '''        (bool(re.search(r"\\bCallback\\s*=\\s*function\\s*\\([^)]*\\)\\s*end\\b", code)),
         "empty UI callback found"),
        # Methods the Snowy v2 objects do not have. The model invents these and
        # they only blow up once the script runs live.
        (bool(re.search(
            r":\\s*(?:Update|UpdateLabel|SetTitle|SetSubtitle|SetText)\\s*\\(",
            code)),
         "calls an undefined Snowy method (Update/UpdateLabel/SetTitle/SetText)"),
        (bool(re.search(r":\\s*Set\\s*\\(", code)),
         "calls an undefined Snowy method (:Set)"),
    )'''
assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline updated")
