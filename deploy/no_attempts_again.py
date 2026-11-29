import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

# 1. keep trying instead of stopping at 5
src = src.replace("        max_attempts: int = 5,\n", "        max_attempts: int = 12,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
print("budgets:", [m.group(1) for m in re.finditer(r"max_attempts: int = (\d+)", src)])

# 2. no attempt counters in anything the operator sees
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
src = re.sub(r'log\.append\(f"attempt \{attempt\}: continuation.*', '', src)
print("attempt strings left:", len(re.findall(r"attempt \{attempt\}", src)))

# 3. the Snowy contract has no :Set(...) either
old_guard = '''        (bool(re.search(r"\\:\\s*(?:Update|UpdateLabel|SetTitle|SetSubtitle|SetText)\\s*\\(", code)),
         "calls an undefined Snowy method (Update/UpdateLabel/SetTitle/SetText)"),'''
new_guard = '''        (bool(re.search(
            r"\\:\\s*(?:Update|UpdateLabel|SetTitle|SetSubtitle|SetText|Set)\\s*\\(",
            code)),
         "calls an undefined Snowy method (Update/UpdateLabel/SetTitle/SetText/Set)"),'''
assert src.count(old_guard) == 1, src.count(old_guard)
src = src.replace(old_guard, new_guard, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline updated")
