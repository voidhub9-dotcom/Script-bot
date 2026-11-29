import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

# 1. keep trying until the check passes (budget guard still applies)
src = src.replace("        max_attempts: int = 1,\n", "        max_attempts: int = 12,\n", 1)
src = src.replace("        max_attempts: int = 1,\n", "        max_attempts: int = 6,\n", 1)
src = src.replace("        max_attempts: int = 3,\n", "        max_attempts: int = 6,\n", 1)
print("attempt budgets:", [m.group(1) for m in re.finditer(r"max_attempts: int = (\d+)", src)])

# 2. remaining attempt-prefixed log lines -> plain messages
src = re.sub(r'log\.append\(f"attempt \{attempt\}: ([^"]*)"\)', r'log.append(f"\1")', src)
src = re.sub(r'log\.extend\(f"attempt \{attempt\}: \{issue\}" for issue in issues\)',
             'log.extend(issues)', src)
src = re.sub(r'log\.extend\(\[f"attempt \{attempt\}: \{line\}" for line in detail\]\)',
             'log.extend(detail)', src)
print("attempt prefixes left:", len(re.findall(r'attempt \{attempt\}', src)))

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline updated")
