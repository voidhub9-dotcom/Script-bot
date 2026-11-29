import re
import subprocess
import time

SOCK = "probe_model_list"
BIN = "/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff"
CWD = "/home/ubuntu/scriptbot2/data/fbcli_work"
CARD = re.compile(r"^\s*\u2502\s*(\u203a)?\s*(.+?)\s*\u2022\s")


def run(*args):
    return subprocess.run(["tmux", "-L", SOCK, *args], capture_output=True, text=True, timeout=30)


def pane(scroll=200):
    return run("capture-pane", "-p", "-t", "fb", "-S", f"-{scroll}").stdout


def cards():
    out = []
    for line in pane(120).splitlines():
        m = CARD.match(line)
        if m:
            out.append((bool(m.group(1)), m.group(2).strip()))
    return out


def main() -> int:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    time.sleep(0.5)
    run("new-session", "-d", "-s", "fb", "-x", "140", "-y", "50", BIN, "--trust-agents", "--cwd", CWD)
    for _ in range(60):
        time.sleep(1)
        if "Enter a coding task" in pane(60):
            break
    run("send-keys", "-t", "fb", "-l", "/model")
    time.sleep(1)
    run("send-keys", "-t", "fb", "Enter")
    time.sleep(3)

    seen = []
    for _ in range(40):
        for marked, name in cards():
            if name not in seen:
                seen.append(name)
        run("send-keys", "-t", "fb", "Down")
        time.sleep(0.15)
    print("TOTAL", len(seen))
    for i, name in enumerate(seen, 1):
        print(i, name)
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
