import os

ENV = "/home/ubuntu/scriptbot2/.env"
WANT = {
    "OPENROUTER_MODEL": "qwen/qwen3-coder-next",
    "OPENROUTER_FALLBACK_MODELS": "qwen/qwen3-coder-flash,qwen/qwen3-coder",
}

with open(ENV, encoding="utf-8") as handle:
    lines = handle.read().splitlines()

seen = set()
out = []
for line in lines:
    name = line.split("=", 1)[0].strip()
    if name in WANT and not line.lstrip().startswith("#"):
        out.append(f"{name}={WANT[name]}")
        seen.add(name)
    else:
        out.append(line)
for name, value in WANT.items():
    if name not in seen:
        out.append(f"{name}={value}")

tmp = ENV + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="") as handle:
    handle.write("\n".join(out).rstrip("\n") + "\n")
os.chmod(tmp, 0o600)
os.replace(tmp, ENV)

for line in out:
    if line.split("=", 1)[0] in WANT:
        print(line)
