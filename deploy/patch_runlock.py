import re
import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

src = open(PATH, encoding="utf-8").read()

# ---------- part 1: imports, BusyRun, locks ----------
old = "from __future__ import annotations\n\nimport asyncio\nimport json\nimport logging\nimport os\nimport re\n"
new = "from __future__ import annotations\n\nimport asyncio\nimport json\nimport logging\nimport os\nimport re\nimport time\n"
assert src.count(old) == 1, "imports"
src = src.replace(old, new, 1)

old = """class VerificationFailed(RuntimeError):
    def __init__(self, log: list[str]) -> None:
        super().__init__("verification failed after all attempts")
        self.log = log"""
new = """class VerificationFailed(RuntimeError):
    def __init__(self, log: list[str]) -> None:
        super().__init__("verification failed after all attempts")
        self.log = log


class BusyRun(RuntimeError):
    \"\"\"Raised when a generation for the same game is already running.\"\"\""""


assert src.count(old) == 1, "busyclass"
src = src.replace(old, new, 1)

old = """    def __init__(self, config: Config, llm=None) -> None:
        self.config = config
        self.llm = llm or self._default_llm(config)"""
new = """    def __init__(self, config: Config, llm=None) -> None:
        self.config = config
        self.llm = llm or self._default_llm(config)
        self._run_locks: dict[str, float] = {}

    _RUN_TTL = 900.0

    def _claim(self, key: str) -> str | None:
        now = time.monotonic()
        held = self._run_locks.get(key)
        if held is not None and now - held < self._RUN_TTL:
            return None
        self._run_locks[key] = now
        return key

    def _release(self, key: str | None) -> None:
        if key:
            self._run_locks.pop(key, None)"""
assert src.count(old) == 1, "locks"
src = src.replace(old, new, 1)

lines = src.splitlines()


def find_def(name: str, start: int = 0) -> int:
    for i in range(start, len(lines)):
        if re.match(r"    (?:async )?def " + name + r"\(", lines[i]):
            return i
    raise AssertionError("def not found: " + name)


def body_end(def_idx: int) -> int:
    for i in range(def_idx + 1, len(lines)):
        if re.match(r"    (?:async )?def |    @|^class |^def |^async def ", lines[i]):
            return i
    return len(lines)


def sig_end(def_idx: int) -> int:
    for i in range(def_idx, len(lines)):
        if lines[i].rstrip().endswith(":"):
            return i
    raise AssertionError("sig end not found")


def wrap(fn_name: str, claim_at: str, key_expr: str) -> None:
    """Wrap fn body in claim/try/finally. claim_at: 'top' or a unique anchor line prefix."""
    global lines
    d = find_def(fn_name)
    end = body_end(d)
    se = sig_end(d)
    if claim_at == "top":
        ins = se + 1
        head = [
            " " * 8 + f'run_key = self._claim({key_expr})',
            " " * 8 + "if run_key is None:",
            " " * 12 + f'raise BusyRun({key_expr})',
            " " * 8 + "try:",
        ]
    else:
        anchor = None
        for i in range(se + 1, end):
            if lines[i].strip().startswith(claim_at):
                anchor = i
                break
        assert anchor is not None, "anchor missing: " + claim_at
        ins = anchor
        head = [
            " " * 8 + f'run_key = self._claim({key_expr})',
            " " * 8 + "if run_key is None:",
            " " * 12 + f'raise BusyRun({key_expr})',
            " " * 8 + "try:",
        ]
    tail = [
        " " * 8 + "finally:",
        " " * 12 + "self._release(run_key)",
    ]
    # reindent old body
    for i in range(ins, end):
        if lines[i].strip():
            lines[i] = "    " + lines[i]
    lines[ins:ins] = head
    end2 = end + len(head)
    lines[end2:end2] = [""] + tail
    print(f"wrapped {fn_name}: body lines {ins}-{end2}")


# bottom-up so earlier line numbers stay valid: _revise, reverify, fix/update need no wrap (via _revise), generate last
wrap("_revise", "top", '"rev:{0}".format(ref.place_id)')
wrap("reverify", "top", '"rev:{0}".format(ref.place_id)')
wrap(
    "generate",
    'await _emit(f"📡',
    '"gen:{0}".format(ref.place_id)',
)

src = "\n".join(lines) + "\n"
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("wrap ok")
