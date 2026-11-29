PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\tests\test_mcp.py"
lines = open(PATH, encoding="utf-8").read().splitlines(keepends=False)

out = []
changed = 0
for line in lines:
    stripped = line.lstrip()
    if stripped.startswith("return ('{\"{"):
        indent = line[: len(line) - len(line.lstrip())]
        # rebuild with doubled backslashes so the runtime string keeps \"
        content = stripped[len("return ('") :]
        content = content.replace("\\", "\\\\")
        out.append(indent + "return ('" + content)
        changed += 1
        continue
    if line.lstrip().startswith("'\\\"args"):
        indent = line[: len(line) - len(line.lstrip())]
        content = line.strip()
        content = content.replace("\\", "\\\\")
        out.append(indent + content)
        changed += 1
        continue
    out.append(line)

print("changed lines:", changed)
open(PATH, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
