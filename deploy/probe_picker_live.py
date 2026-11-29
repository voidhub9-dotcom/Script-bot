import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm_cli import FreebuffCLIClient, picker_cards, status_model

CLIENT = FreebuffCLIClient(
    binary="/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff",
    model="",
    workdir="/home/ubuntu/scriptbot2/data/fbcli_work",
    timeout=60,
)
SOCK = "probemodel"


def main() -> int:
    tmux = CLIENT._tmux
    tmux(SOCK, "kill-server")
    import time

    time.sleep(0.5)
    tmux(
        SOCK, "new-session", "-d", "-s", "fb", "-x", "140", "-y", "50",
        CLIENT.binary, "--trust-agents", "--cwd", CLIENT.workdir,
    )
    for _ in range(60):
        time.sleep(1)
        if "Enter a coding task" in CLIENT._pane(SOCK, 60):
            break
    print("booted; status before:", status_model(CLIENT._pane(SOCK, 40)))
    for want in ("Nemotron 3.5 Lightning", "Muse Spark 1.3", "Claude Haiku 5.5"):
        got = CLIENT._select_model(SOCK, want)
        print(f"want={want!r} -> actual={got!r}")
        time.sleep(1)
        print("   status bar:", status_model(CLIENT._pane(SOCK, 40)))
    tmux(SOCK, "kill-server")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
