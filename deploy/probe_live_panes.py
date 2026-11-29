import glob
import os
import subprocess


def cap(name: str) -> str:
    try:
        res = subprocess.run(
            ["tmux", "-L", name, "capture-pane", "-p", "-t", "fb", "-S", "-60"],
            capture_output=True, text=True, timeout=8,
        )
        return res.stdout
    except subprocess.TimeoutExpired:
        return "<timeout>"
    except Exception as exc:
        return f"<{type(exc).__name__}>"


def alive(name: str) -> bool:
    try:
        res = subprocess.run(
            ["tmux", "-L", name, "list-sessions", "-F", "#{session_name}"],
            capture_output=True, text=True, timeout=8,
        )
        return res.returncode == 0 and res.stdout.strip() != ""
    except Exception:
        return False


socks = sorted(glob.glob("/tmp/tmux-1001/fbcli*"), key=os.path.getmtime, reverse=True)[:6]
print("sockets:", [os.path.basename(s) for s in socks])
for s in socks:
    name = os.path.basename(s)
    if not alive(name):
        print(f"=== {name}: dead ===")
        continue
    body = cap(name)
    lines = [ln for ln in body.splitlines() if ln.strip()]
    print(f"=== {name} (live, {len(lines)} lines) ===")
    for ln in lines[-10:]:
        print(ln[:160])
