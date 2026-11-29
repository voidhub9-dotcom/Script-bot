PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
lines = open(PATH, encoding="utf-8").read().splitlines()

start = None
for i, line in enumerate(lines):
    if line.strip() == "= [":
        start = i
        break
if start is None:
    print("nothing to remove")
    raise SystemExit(0)

depth = 0
end = None
for j in range(start, len(lines)):
    depth += lines[j].count("[") - lines[j].count("]")
    if depth == 0 and "]" in lines[j]:
        end = j
        break

del lines[start:end + 1]
# trim a leading blank line left behind
while start < len(lines) and lines[start].strip() == "":
    del lines[start]

open(PATH, "w", encoding="utf-8", newline="").write("\n".join(lines) + "\n")
print(f"removed stale model table lines {start + 1}-{end + 1}")
