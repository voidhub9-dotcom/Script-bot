import os
import sys

ENV = "/home/ubuntu/scriptbot2/.env"
WANT = {
    "MONTHLY_API_BUDGET_USD": "8.00",
    "MAX_API_REQUESTS_PER_RUN": "16",
    "BRIDGE_BREAKER_THRESHOLD": "2",
    "BRIDGE_BREAKER_COOLDOWN": "120",
}

lines = []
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
print("added:", ", ".join(sorted(WANT)))
