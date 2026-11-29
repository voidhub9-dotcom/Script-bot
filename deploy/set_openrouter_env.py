import os
import sys

ENV = "/home/ubuntu/scriptbot2/.env"
KEYFILE = "/tmp/or_key"
WANT = {
    "OPENROUTER_MODEL": "qwen/qwen3-coder-next",
    "FREEBUFF_CLI": "0",
}

key = open(KEYFILE, encoding="utf-8").read().strip()
if not key.startswith("sk-or-"):
    print("ABORT: key file does not look like an OpenRouter key")
    sys.exit(1)

lines = []
try:
    with open(ENV, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
except FileNotFoundError:
    lines = []

updates = dict(WANT)
updates["OPENROUTER_API_KEY"] = key
seen = set()
out = []
for line in lines:
    name = line.split("=", 1)[0].strip()
    if name in updates and not line.lstrip().startswith("#"):
        out.append(f"{name}={updates[name]}")
        seen.add(name)
    else:
        out.append(line)
for name, value in updates.items():
    if name not in seen:
        out.append(f"{name}={value}")

tmp = ENV + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="") as handle:
    handle.write("\n".join(out).rstrip("\n") + "\n")
os.chmod(tmp, 0o600)
os.replace(tmp, ENV)

try:
    os.remove(KEYFILE)
except OSError:
    pass

names = sorted(
    line.split("=", 1)[0]
    for line in out
    if "=" in line and not line.lstrip().startswith("#")
)
print("env keys:", ", ".join(names))
print("model set to:", updates["OPENROUTER_MODEL"])
