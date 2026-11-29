PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

pairs = [
    (
        '''                    "Generating the script…"
                    if attempt == 1
                    else f"Generating the script (attempt {attempt} of {max_attempts})…"''',
        '''                    "Generating the script…"
                    if attempt == 1
                    else "Fixing the startup error and regenerating…"''',
    ),
    (
        '''                    "Revising the script…"
                    if attempt == 1
                    else f"Revising the script (attempt {attempt} of {max_attempts})…"''',
        '''                    "Revising the script…"
                    if attempt == 1
                    else "Fixing the startup error and revising…"''',
    ),
]

for old, new in pairs:
    if src.count(old) == 1:
        src = src.replace(old, new, 1)
        print("ok emit")
    else:
        print("MISS", src.count(old))

open(PATH, "w", encoding="utf-8", newline="").write(src)
