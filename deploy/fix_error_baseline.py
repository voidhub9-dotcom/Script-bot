PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''def _new_errors(before: list[str], after: list[str]) -> list[str]:
    return [line for line in _new_lines(before, after) if _looks_like_error(line)]'''

new = '''_CONSOLE_STAMP = re.compile(r"\\[Message(?:Error|Warning|Output)\\s+t=[\\d.]+\\]\\s*", re.I)


def _error_signature(line: str) -> str:
    """Message identity without timestamps or repeat counts.

    A stale script left running in the game repeats the same error many times
    per second. Treating each occurrence as new poisons every later run, so
    compare signatures and only report ones absent from the baseline.
    """
    body = _CONSOLE_STAMP.sub("", line).strip()
    body = re.sub(r"\\s+", " ", body)
    return body[:300]


def _new_errors(before: list[str], after: list[str]) -> list[str]:
    seen = {_error_signature(line) for line in before if _looks_like_error(line)}
    fresh: list[str] = []
    reported: set[str] = set()
    for line in after:
        if not _looks_like_error(line):
            continue
        sig = _error_signature(line)
        if sig in seen or sig in reported:
            continue
        reported.add(sig)
        fresh.append(line)
    return fresh'''

assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("error baseline now compares signatures")
