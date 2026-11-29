import os
import subprocess
import time

SOCK = "probe_model_pick"
BIN = "/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff"
CWD = "/home/ubuntu/scriptbot2/data/fbcli_work"


def run(*args, **kw):
    return subprocess.run(["tmux", "-L", SOCK, *args], capture_output=True, text=True, timeout=30, **kw)


def pane(scroll=200):
    return run("capture-pane", "-p", "-t", "fb", "-S", f"-{scroll}").stdout


def main() -> int:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    time.sleep(0.5)
    run("new-session", "-d", "-s", "fb", "-x", "140", "-y", "50", BIN, "--trust-agents", "--cwd", CWD)
    for _ in range(60):
        time.sleep(1)
        if "Enter a coding task" in pane(60):
            break
    print("=== BOOT OK ===")
    run("send-keys", "-t", "fb", "-l", "/model")
    time.sleep(1)
    run("send-keys", "-t", "fb", "Enter")
    time.sleep(3)
    body = pane(120)
    print("=== PICKER ===")
    print(body[-3000:])
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
