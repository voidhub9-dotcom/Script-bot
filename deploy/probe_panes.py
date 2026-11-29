import glob
import json
import os
import subprocess
import sys

def sessions():
    try:
        out = subprocess.run(
            ["tmux", "ls", "-F", "#{session_name}"],
            capture_output=True, text=True, timeout=15,
        ).stdout
    except Exception as exc:
        print("tmux ls failed:", exc)
        return []
    return [s.strip() for s in out.splitlines() if s.strip()]


def sockets():
    pattern = os.path.expanduser("~/.tmux*") if hasattr(os, "getuid") else "/tmp/tmux-*"
    found = []
    for path in glob.glob("/tmp/tmux-*"):
        found.append(path)
    return found


def main() -> int:
    names = sessions()
    print("sessions:", names or "(none in default socket)")
    for sock in glob.glob("/tmp/tmux-*"):
        try:
            out = subprocess.run(
                ["tmux", "-L", os.path.basename(sock).split("-", 1)[1], "ls", "-F", "#{session_name}"],
                capture_output=True, text=True, timeout=10,
            ).stdout.splitlines()
        except Exception:
            continue
        for name in out:
            name = name.strip()
            if not name:
                continue
            print(f"=== {name} (socket {sock}) ===")
            cap = subprocess.run(
                ["tmux", "-L", os.path.basename(sock).split("-", 1)[1], "capture-pane", "-p", "-t", name, "-S", "-30"],
                capture_output=True, text=True, timeout=10,
            ).stdout
            print("\n".join(cap.splitlines()[-14:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
