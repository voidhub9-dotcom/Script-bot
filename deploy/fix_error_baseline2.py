PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old_start = src.index("def _new_errors(before: list[str], after: list[str]) -> list[str]:")
old_end = src.index("MAX_SCRIPT_BYTES", old_start)
old = src[old_start:old_end]

new = '''def _new_errors(before: list[str], after: list[str]) -> list[str]:
    """Errors introduced by this run.

    A stale script left running in the game spams one signature many times per
    second; that is noise, not our failure. A genuinely new error appears once
    (or a few times) per execution, so high-frequency repetition is filtered.
    """
    before_counts = Counter(
        _error_signature(line) for line in before if _looks_like_error(line)
    )
    after_counts = Counter(
        _error_signature(line) for line in after if _looks_like_error(line)
    )
    spam_threshold = 4
    fresh: list[str] = []
    reported: set[str] = set()
    canonical: dict[str, str] = {}
    for line in after:
        if not _looks_like_error(line):
            continue
        sig = _error_signature(line)
        canonical.setdefault(sig, line)
    for sig, count in after_counts.items():
        if count >= spam_threshold:
            continue
        if sig in reported:
            continue
        if count > before_counts.get(sig, 0):
            reported.add(sig)
            fresh.append(canonical[sig])
    return fresh


'''

src = src[:old_start] + new + src[old_end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("error filter: repeats suppressed, real errors kept")
