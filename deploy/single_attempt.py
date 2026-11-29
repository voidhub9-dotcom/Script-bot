import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()


def sub(old, new, label, count=1):
    global src
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: {got}x")
        raise SystemExit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


# 1. the exception carries the last candidate so it can still be delivered
sub(
    '''class VerificationFailed(RuntimeError):
    def __init__(self, log: list[str]) -> None:
        super().__init__("verification failed after all attempts")
        self.log = log''',
    '''class VerificationFailed(RuntimeError):
    def __init__(self, log: list[str], script: str = "") -> None:
        super().__init__("verification failed")
        self.log = log
        # Last candidate, so the operator still gets output instead of nothing.
        self.script = script''',
    "exc/script",
)

# 2. single attempt by default: deliver, don't loop
sub("        max_attempts: int = 5,", "        max_attempts: int = 1,", "gen/attempts")
sub("        max_attempts: int = 3,", "        max_attempts: int = 1,", "revision/attempts", count=2)

# 3. strip attempt prefixes and internal bookkeeping from the visible log
src = re.sub(r'log\.append\(f"attempt \{attempt\}: ([^"]*)"\)', r'log.append(f"\1")', src)
src = re.sub(
    r'log\.append\("failed candidate saved: " \+ saved\)',
    'LOG.info("failed candidate saved: %s", saved)',
    src,
)
src = re.sub(
    r'log\.append\(f"failed candidate saved: \{saved\}"\)',
    'LOG.info("failed candidate saved: %s", saved)',
    src,
)
print("ok log prefixes")

# 4. pass the final candidate with the failure
src = src.replace(
    "            if not verified:\n                raise VerificationFailed(log)",
    "            if not verified:\n                raise VerificationFailed(log, script)",
)
src = src.replace(
    "        if not verified:\n            raise VerificationFailed(log)",
    "        if not verified:\n            raise VerificationFailed(log, script)",
)
print("ok raise/carry script")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline updated")
