PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()


def sub(old, new, label):
    global src
    got = src.count(old)
    if got != 1:
        print(f"ABORT {label}: {got}x")
        raise SystemExit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


# 1. honest badge wording
sub(
    '    badge = "Load checked" if result.verified else "Unverified"',
    '    badge = ("UI startup checked (features untested)"\n'
    '             if result.verified else "Unverified")',
    "badge",
)

# 2. no attempt counter in the card
sub(
    '''    if result.attempts:
        stats.append(f"{result.attempts} attempt" + ("s" if result.attempts != 1 else ""))
''',
    "",
    "attempts",
)

# 3. surface provider-reported API cost when available
sub(
    '''    if result.client_name:
        stats.append(f"client `{result.client_name}`")''',
    '''    if result.client_name:
        stats.append(f"client `{result.client_name}`")
    known_cost = float(getattr(result, "known_api_cost_usd", 0.0) or 0.0)
    unknown_calls = int(getattr(result, "unknown_api_cost_calls", 0) or 0)
    if known_cost > 0 or unknown_calls:
        cost_text = f"API ${known_cost:.5f}"
        if unknown_calls:
            cost_text += f" + {unknown_calls} unknown"
        stats.append(cost_text)''',
    "cost",
)

# 4. never show earlier failed attempts as green checks on a passing run
sub(
    '''    checklist = ""
    if result.verification:
        marks = [f"{emo('ivory_check')} {line[:150]}" for line in result.verification[-8:]]''',
    '''    checklist = ""
    if result.verification:
        entries = result.verification
        if result.verified:
            # A passing run may include older failed attempts; show only the
            # final load onward so green checks never decorate an error.
            last_load = [i for i, line in enumerate(entries)
                         if line == "script loaded in live client"]
            if last_load:
                entries = entries[last_load[-1]:]
        marks = []
        for line in entries[-8:]:
            bad = any(word in line.lower() for word in
                      ("error", "failed", "not callable", "unavailable"))
            marks.append(f"{emo('ivory_warn') if bad else emo('ivory_check')} {line[:150]}")''',
    "checklist",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("candidate card improvements ported")
