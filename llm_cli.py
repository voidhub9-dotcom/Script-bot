from __future__ import annotations

import asyncio
import datetime
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from llm import LLMError

BEGIN = "@@BEGIN@@"
END = "@@END@@"

ANSI_RE = re.compile(
    r"\x1b\[[0-9;?]*[a-zA-Z]"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)

CHROME_RES = [
    re.compile(r"Ad \[Report"),
    re.compile(r"End session"),
    re.compile(r"for history"),
    re.compile(r"/model to change"),
    re.compile(r"Enter a coding task"),
    re.compile(r"Try one of these"),
    re.compile(r"^\s*→"),
    re.compile(r"1h left"),
    re.compile(r"Refer friends"),
    re.compile(r"Copy invite link"),
    re.compile(r"Try Exa"),
    re.compile(r"^\[\d+:\d+ [AP]M\]"),
    re.compile(r"Press ENTER"),
    re.compile(r"Your first message starts the session"),
    re.compile(r"Some models aren.?t available"),
    re.compile(r"Chat: (New chat|.*)"),
    re.compile(r"• \d+s •"),
    re.compile(r"^\s*[⎘△▽•]\s*$"),
]

FAIL_RES = [
    re.compile(r"rate.?limit", re.IGNORECASE),
    re.compile(r"too many requests", re.IGNORECASE),
    re.compile(r"something went wrong", re.IGNORECASE),
    re.compile(r"session (expired|invalid)", re.IGNORECASE),
    re.compile(r"not logged in", re.IGNORECASE),
]


def strip_ansi(data: str) -> str:
    return ANSI_RE.sub("", data)


def clean_lines(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if all(ch in "│╭╰╮╯─ " for ch in stripped):
            continue
        if any(rx.search(line) for rx in CHROME_RES):
            continue
        out.append(line.rstrip())
    return out


_UI_NOISE = (
    "add to the current task",
    "enter a coding task",
    "/model to change",
    "for history",
    "esc",
    "working...",
    "choose model",
    "enter select",
    "tab reasoning",
    "may use data for ai training",
    "×",
)


def live_tail(pane_text: str, max_lines: int = 8, max_chars: int = 600) -> str:
    """Most recent lines of model output, with the TUI chrome removed."""
    text = strip_ansi(pane_text or "")
    keep: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        low = stripped.lower()
        # box drawing / separators
        if all(ch in "\u2500\u2501\u2502\u2503\u250c\u2510\u2514\u2518\u251c\u2524"
                       "\u256d\u256e\u2570\u256f\u2508\u2550\u2551\u2554\u2557"
                       "\u255a\u255d\u2550 "
               for ch in stripped):
            continue
        if stripped.startswith(("\u2502", "\u256d", "\u2570", "\u2554", "\u255a", "\u250c", "\u2514")):
            inner = line.lstrip(" \u2502\u256d\u256e\u2570\u256f\u2500").rstrip("\u2502 \u2500")
            if not inner.strip():
                continue
            line = inner
            low = inner.strip().lower()
        if stripped in (BEGIN, END):
            continue
        if any(noise in low for noise in _UI_NOISE):
            continue
        if re.match(r"^[\d\s]+$", line.strip()):
            continue
        keep.append(line)
    tail = "\n".join(keep[-max_lines:])
    if len(tail) > max_chars:
        tail = tail[-max_chars:]
        newline = tail.find("\n")
        if 0 <= newline < len(tail) - 1:
            tail = tail[newline + 1:]
    return tail


def extract_answer(pane_text: str) -> str:
    """Select the *last* transport-marked answer, never terminal chrome.

    Keep an incomplete BEGIN payload so the pipeline can request continuation,
    rather than silently taking the last 120 lines of the CLI interface.
    """
    text = strip_ansi(pane_text or "")
    start = text.rfind(BEGIN)
    if start == -1:
        return ""
    end = text.find(END, start + len(BEGIN))
    if end != -1:
        return text[start + len(BEGIN):end].strip()
    # Mark unfinished transport explicitly for the Lua extractor.
    partial = text[start + len(BEGIN):].strip()
    return f"{BEGIN}\n{partial}" if partial else ""


def failure_hint(pane_text: str) -> str | None:
    text = strip_ansi(pane_text)
    for rx in FAIL_RES:
        match = rx.search(text)
        if match:
            i = max(0, match.start() - 120)
            return text[i : match.end() + 120].strip()
    return None


def status_model(pane_text: str) -> str:
    """Model name from the CLI status bar, tolerant of separators."""
    text = strip_ansi(pane_text or "")
    found = ""
    for line in text.splitlines():
        if "/model to change" not in line:
            continue
        head = re.split(r"[\u2022\u00b7]", line)[0]
        head = re.split(r"\s{2,}", head)[0]
        head = re.sub(r"[^A-Za-z0-9 .\-/()+]", "", head).strip(" /")
        if head:
            found = head
    return found


def row_matches(pane_text: str, filt: str) -> bool:
    text = strip_ansi(pane_text).lower()
    needle = filt.lower()
    hits = 0
    for line in text.splitlines():
        if needle not in line:
            continue
        if "enter a coding task" in line:
            continue
        if "1x" in line or "2x" in line or "3x" in line or "•" in line or "›" in line:
            hits += 1
    return hits >= 1


CARD = re.compile(r"^\s*\u2502\s*(\u203a)?\s*(.+?)\s*\u2022\s")
_WS = re.compile(r"[^a-z0-9]+")


def _norm(text: str) -> str:
    return _WS.sub(" ", (text or "").lower()).strip()


def _model_tokens(text: str) -> list[str]:
    return [t for t in _norm(text).split() if len(t) > 1]


def picker_cards(pane_text: str) -> list[tuple[bool, str]]:
    """Model rows in the picker, in visual order: (highlighted, name)."""
    cards: list[tuple[bool, str]] = []
    for line in strip_ansi(pane_text or "").splitlines():
        match = CARD.match(line)
        if match:
            cards.append((bool(match.group(1)), match.group(2).strip()))
    return cards


def match_card(cards: list[tuple[bool, str]], want: str) -> int:
    """Index of the picker row best matching want, or -1."""
    target = _norm(want)
    if not target:
        return -1
    tokens = _model_tokens(want)
    best, best_score = -1, 0
    for idx, (_, name) in enumerate(cards):
        norm = _norm(name)
        if norm == target:
            return idx
        score = 0
        if norm.startswith(target) or target.startswith(norm):
            score = 100 + len(norm)
        else:
            hits = sum(1 for token in tokens if token in norm)
            if tokens:
                ratio = hits / len(tokens)
                if ratio >= 0.6:
                    score = int(ratio * 50)
        if score > best_score:
            best, best_score = idx, score
    return best


def status_matches(actual: str, want: str) -> bool:
    if not actual:
        return False
    tokens = _model_tokens(want)
    norm_actual = _norm(actual)
    if not tokens:
        return False
    hit = sum(1 for token in tokens if token in norm_actual)
    return hit >= max(1, len(tokens) - 1)


class FreebuffCLIClient:
    """Drive the official FreeBuff CLI (user's own login) through tmux."""

    def __init__(
        self,
        binary: str = "",
        workdir: str = "",
        model: str = "",
        timeout: int = 600,
    ) -> None:
        self.binary = (
            binary
            or shutil.which("freebuff")
            or "/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff"
        )
        self.workdir = workdir or tempfile.mkdtemp(prefix="fbcli_")
        self.model = model
        self.timeout = timeout
        self.last_provider = ""
        self.last_model_actual = ""
        self._lock = asyncio.Lock()
        self._active_lock = threading.Lock()
        self._active_socket: str | None = None
        self._active_stop: threading.Event | None = None

    def _check_stopped(self) -> None:
        with self._active_lock:
            stop = self._active_stop
        if stop is not None and stop.is_set():
            raise LLMError("freebuff generation cancelled")

    def _tmux(self, sock: str, *args: str) -> str:
        try:
            proc = subprocess.run(
                ["tmux", "-L", sock, *args],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise LLMError(f"tmux unavailable: {exc}") from exc
        return proc.stdout

    def _pane(self, sock: str, scroll: int = 600) -> str:
        return self._tmux(sock, "capture-pane", "-t", "fb", "-p", "-S", f"-{scroll}")

    def _wait_for(self, sock: str, text: str, timeout: float) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self._check_stopped()
            try:
                if text in self._pane(sock, 60):
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    def _build_prompt_file(self, messages: list[dict]) -> str:
        parts: list[str] = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            if isinstance(content, list):
                content = "\n".join(
                    p.get("text", "") for p in content if isinstance(p, dict)
                )
            parts.append(f"# {role.upper()}\n{content}")
        path = os.path.join(self.workdir, "prompt.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n\n".join(parts) + "\n")
        return path

    def _open_picker(self, sock: str) -> bool:
        self._tmux(sock, "send-keys", "-t", "fb", "-l", "/model")
        time.sleep(1)
        self._tmux(sock, "send-keys", "-t", "fb", "Enter")
        return self._wait_for(sock, "choose model", 25)

    def _select_model(self, sock: str, filt: str) -> str:
        """Walk the picker from the top until the wanted model is highlighted."""
        if not self._open_picker(sock):
            self._tmux(sock, "send-keys", "-t", "fb", "Escape")
            return ""

        # go to the top of the list first, then count rows down to the target
        for _ in range(30):
            self._check_stopped()
            self._tmux(sock, "send-keys", "-t", "fb", "Up")
            time.sleep(0.05)
        time.sleep(0.3)

        target_row = -1
        for row in range(60):
            self._check_stopped()
            cards = picker_cards(self._pane(sock, 200))
            if not cards:
                time.sleep(0.15)
                continue
            marked = next((i for i, (m, _) in enumerate(cards) if m), -1)
            if marked != -1:
                current_name = cards[marked][1]
                if match_card([(True, current_name)], filt) == 0:
                    target_row = row
                    break
            self._tmux(sock, "send-keys", "-t", "fb", "Down")
            time.sleep(0.12)

        if target_row == -1:
            self._tmux(sock, "send-keys", "-t", "fb", "Escape")
            time.sleep(1)
            return ""

        self._tmux(sock, "send-keys", "-t", "fb", "Enter")
        time.sleep(3)
        return status_model(self._pane(sock, 60))

    def _run_once(self, messages: list[dict], model: str | None, max_tokens: int,
                  on_token=None, stop_event: threading.Event | None = None) -> str:
        if stop_event is not None and stop_event.is_set():
            raise LLMError("freebuff generation cancelled")
        if not self.binary or not os.path.exists(self.binary):
            raise LLMError("freebuff CLI binary not found")
        os.makedirs(self.workdir, exist_ok=True)
        self._build_prompt_file(messages)
        prompt_path = os.path.join(self.workdir, "prompt.md")
        with open(prompt_path, "rb") as handle:
            digest = hashlib.sha1(handle.read()).hexdigest()[:8]
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        sock = f"fbcli{uuid.uuid4().hex[:8]}"
        with self._active_lock:
            self._active_socket = sock
            self._active_stop = stop_event
        sent = (
            f"[task {digest} @ {stamp}] Read the file prompt.md in the working "
            "directory and follow its instructions exactly. Do not run shell "
            "commands. Do not create, edit, or delete files. Do not ask "
            "questions. Write your complete answer directly in the chat, "
            f"starting with a line containing only {BEGIN} "
            f"and ending with a line containing only {END}."
        )
        try:
            self._check_stopped()
            self._tmux(sock, "kill-server")
            time.sleep(0.5)
            self._tmux(
                sock, "new-session", "-d", "-s", "fb", "-x", "140", "-y", "50",
                self.binary, "--trust-agents", "--cwd", self.workdir,
            )
            self._tmux(sock, "set-option", "-w", "-t", "fb", "history-limit", "20000")
            _ = prompt_path
            _ = max_tokens
            if not self._wait_for(sock, "Enter a coding task", 120):
                raise LLMError("freebuff CLI did not boot")
            want = (model or self.model or "").strip()
            self.last_model_actual = ""
            if want:
                try:
                    self.last_model_actual = self._select_model(sock, want)
                except Exception:
                    self.last_model_actual = ""
            self._tmux(sock, "send-keys", "-t", "fb", "-l", sent)
            time.sleep(1)
            self._tmux(sock, "send-keys", "-t", "fb", "Enter")
            deadline = time.time() + self.timeout
            last = ""
            last_sent = ""
            stable = 0
            final = ""
            started = time.time()
            while time.time() < deadline:
                self._check_stopped()
                time.sleep(8)
                self._check_stopped()
                try:
                    current = self._pane(sock, 20000)
                except Exception:
                    break
                if on_token is not None and current != last_sent:
                    last_sent = current
                    try:
                        on_token(live_tail(current))
                    except Exception:
                        pass
                if current == last:
                    stable += 1
                else:
                    stable = 0
                last = current
                if (
                    stable >= 3
                    and time.time() - started > 45
                    and "Enter a coding task" in current
                ):
                    final = current
                    break
            else:
                final = last
            if not final:
                raise LLMError("freebuff CLI produced no output")
            try:
                with open(
                    os.path.join(self.workdir, "last_pane.txt"), "w", encoding="utf-8"
                ) as handle:
                    handle.write(final)
            except OSError:
                pass
            hint = failure_hint(final)
            if hint:
                raise LLMError(f"freebuff CLI reported a failure: {hint[:400]}")
            answer = extract_answer(final)
            if not answer:
                raise LLMError("could not parse an answer from freebuff CLI output")
            return answer
        finally:
            try:
                self._tmux(sock, "kill-server")
            except Exception:
                pass
            with self._active_lock:
                if self._active_socket == sock:
                    self._active_socket = None
                    self._active_stop = None

    async def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        max_tokens: int = 8192,
        on_token=None,
    ) -> str:
        async with self._lock:
            # asyncio.to_thread cancellation doesn't stop the worker thread.
            # Keep the worker alive under shield, signal it, and terminate its
            # tmux socket when Discord's Stop button cancels this coroutine.
            stop = threading.Event()
            worker = asyncio.create_task(
                asyncio.to_thread(self._run_once, messages, model, max_tokens,
                                  on_token, stop)
            )
            # If the shielded worker is abandoned after a cancel, its later
            # exception must not surface as "Task exception was never retrieved".
            worker.add_done_callback(
                lambda t: t.exception() if not t.cancelled() else None
            )
            try:
                answer = await asyncio.shield(worker)
            except asyncio.CancelledError:
                stop.set()
                with self._active_lock:
                    sock = self._active_socket
                if sock:
                    try:
                        await asyncio.to_thread(self._tmux, sock, "kill-server")
                    except Exception:
                        pass
                try:
                    await asyncio.wait_for(asyncio.shield(worker), timeout=10)
                except (asyncio.TimeoutError, LLMError, OSError):
                    pass
                raise
            self.last_provider = "freebuff-cli"
            return answer
